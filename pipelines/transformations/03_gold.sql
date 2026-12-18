-- =====================================================================================
-- GOLD · two kinds of products
--   (a) SERVING tables, shaped for the agents and synced into Lakebase (low-latency OLTP reads)
--   (b) ANALYTICS tables for the business case, the dashboard and the Genie agent
-- =====================================================================================

-- ------------------------------------------------------------------ (a) SERVING → Lakebase synced tables
CREATE OR REFRESH MATERIALIZED VIEW gold.customer_360 (
  CONSTRAINT has_plan EXPECT (plan_name IS NOT NULL),
  CONSTRAINT valid_phone EXPECT (length(phone_main) = 10)
)
COMMENT 'One row per active customer: profile, plan, products, lines, router and applicable price changes. Serving table (synced to Lakebase). No raw PII: DNI and PIN are hashes, IBAN only last 4.'
AS
WITH prod AS (
  SELECT customer_id, to_json(collect_list(named_struct('product', product_name, 'monthly_fee_eur', monthly_fee_eur))) AS products_json
  FROM silver.products GROUP BY customer_id
), ln AS (
  SELECT customer_id, count(*) AS line_count,
         to_json(collect_list(named_struct('line_id', line_id, 'msisdn', msisdn, 'type', line_type))) AS lines_json
  FROM silver.lines GROUP BY customer_id
), pc AS (
  SELECT c.customer_id, to_json(collect_list(named_struct('change_id', p.change_id, 'product', p.product_code, 'delta_eur', p.delta_eur,
                                                          'effective_date', p.effective_date, 'notified_on', p.notified_on, 'reason', p.reason))) AS price_changes_json
  FROM silver.customers c JOIN silver.price_changes p ON array_contains(p.plan_ids, c.plan_id) GROUP BY c.customer_id
)
SELECT c.customer_id, c.first_name, c.last_name, c.full_name, c.phone_main, c.national_id_hash, c.pin_hash, c.segment, c.plan_id, t.plan_name,
       t.monthly_fee_eur AS plan_fee_eur, t.unlimited_national_calls, c.city, c.region, c.eircode, c.eircode_prefix, c.tenure_months,
       c.value_tier, c.preferred_channel, c.nps_last, c.churn_risk_score, c.iban_last4, c.bank_name,
       coalesce(ln.line_count, 0) AS line_count, ln.lines_json, prod.products_json, pc.price_changes_json, r.router_serial, r.model AS router_model
FROM silver.customers c
LEFT JOIN silver.tariff_plans t ON t.plan_id = c.plan_id
LEFT JOIN prod ON prod.customer_id = c.customer_id
LEFT JOIN ln ON ln.customer_id = c.customer_id
LEFT JOIN pc ON pc.customer_id = c.customer_id
LEFT JOIN silver.routers r ON r.customer_id = c.customer_id;

CREATE OR REFRESH MATERIALIZED VIEW gold.billing_invoices
COMMENT 'Invoice headers with their lines (JSON) and, when a PDF exists, the document-AI extraction + citation bounding boxes. Serving table.'
AS
WITH l AS (
  SELECT invoice_id, to_json(collect_list(named_struct('section', section, 'concept', concept, 'amount_eur', amount_eur,
                                                       'amount_ex_vat_eur', amount_ex_vat_eur, 'phone_line', phone_line))) AS lines_json
  FROM silver.invoice_lines GROUP BY invoice_id
)
SELECT i.*, l.lines_json, d.path AS pdf_path,
       to_json(d.extracted) AS pdf_extraction_json,
       to_json(d.parsed:document:pages) AS pdf_pages_json
FROM silver.invoices i
LEFT JOIN l ON l.invoice_id = i.invoice_id
LEFT JOIN silver.invoice_documents d ON d.invoice_id = i.invoice_id;

CREATE OR REFRESH MATERIALIZED VIEW gold.billing_cdrs
COMMENT 'Rated CDRs enriched with rating-code policy and the customer plan → flags suspected mis-rating. Serving table.'
AS SELECT r.cdr_id, r.customer_id, r.line_id, r.msisdn, r.call_start, r.duration_s, r.destination_type, r.called_number, r.rating_code,
          rc.description AS rating_code_description, rc.status AS rating_code_status, r.charge_eur_ex_vat,
          round(r.charge_eur_ex_vat * 1.23, 2) AS charge_eur_inc_vat, r.billing_period, t.unlimited_national_calls,
          (t.unlimited_national_calls AND r.destination_type = 'national_fixed' AND r.charge_eur_ex_vat > 0 AND rc.status = 'legacy' AND NOT rc.billable_on_unlimited) AS suspected_misrating
FROM silver.cdrs r
JOIN silver.customers c ON c.customer_id = r.customer_id
LEFT JOIN silver.tariff_plans t ON t.plan_id = c.plan_id
LEFT JOIN silver.rating_codes rc ON rc.code = r.rating_code;

CREATE OR REFRESH MATERIALIZED VIEW gold.router_status
COMMENT 'Current router state per customer + last 48 h of events, matching known issues and open area incidents. Serving table.'
AS
WITH ranked AS (
  SELECT *, row_number() OVER (PARTITION BY router_serial ORDER BY event_ts DESC) AS rn FROM silver.router_events
), recent AS (
  SELECT router_serial, to_json(sort_array(collect_list(named_struct('ts', event_ts, 'event', event_type, 'wifi_led', wifi_led,
                                                                     'wifi_clients', wifi_clients, 'firmware', firmware_version, 'detail', detail)))) AS events_48h_json
  FROM silver.router_events WHERE event_ts >= (SELECT max(event_ts) FROM silver.router_events) - INTERVAL 48 HOURS GROUP BY router_serial
)
SELECT r.router_serial, r.customer_id, r.model, r.region, r.eircode, r.eircode_prefix, e.firmware_version, e.event_ts AS last_event_ts,
       e.event_type AS last_event, e.power_led, e.fibre_led, e.wifi_led, e.wifi_clients, recent.events_48h_json,
       ki.issue_id AS known_issue_id, ki.symptom AS known_issue_symptom, ki.resolution AS known_issue_resolution,
       ki.remote_fix_success_rate, inc.incident_id AS area_incident_id, inc.description AS area_incident_description
FROM silver.routers r
LEFT JOIN ranked e ON e.router_serial = r.router_serial AND e.rn = 1
LEFT JOIN recent ON recent.router_serial = r.router_serial
LEFT JOIN silver.known_issues ki ON ki.router_model = r.model AND ki.firmware_version = e.firmware_version AND ki.status = 'open'
LEFT JOIN silver.network_incidents inc ON inc.eircode_prefix = r.eircode_prefix AND inc.status = 'in_progress';

-- ------------------------------------------------------------------ (b) ANALYTICS
CREATE OR REFRESH MATERIALIZED VIEW gold.revenue_assurance_findings
COMMENT 'Revenue assurance: national fixed calls charged with the LEGACY code NFX_LEGACY_OOB on unlimited-calls plans (customer is owed a refund).'
AS SELECT b.customer_id, c.region, c.segment, c.value_tier, b.billing_period, count(*) AS misrated_calls,
          round(sum(b.charge_eur_inc_vat), 2) AS overcharge_eur_inc_vat, min(b.call_start) AS first_call, max(b.call_start) AS last_call
FROM gold.billing_cdrs b JOIN silver.customers c ON c.customer_id = b.customer_id
WHERE b.suspected_misrating
GROUP BY ALL;

CREATE OR REFRESH MATERIALIZED VIEW gold.care_baseline_monthly
COMMENT 'Human contact-centre baseline by month, reason and channel: volume, AHT, FCR, repeat contacts, transfers, truck rolls and cost.'
AS SELECT date_trunc('MONTH', contact_ts) AS month, reason, channel, count(*) AS contacts,
          round(avg(handle_time_s) / 60, 2) AS aht_min, round(avg(CAST(resolved_first_contact AS INT)), 4) AS fcr_rate,
          round(avg(CAST(repeat_within_7d AS INT)), 4) AS repeat_7d_rate, round(avg(transfers), 3) AS avg_transfers,
          sum(CAST(truck_roll AS INT)) AS truck_rolls, round(sum(truck_roll_cost_eur), 2) AS truck_roll_cost_eur,
          round(sum(contact_cost_eur), 2) AS contact_cost_eur, round(avg(csat), 2) AS csat, round(avg(nps), 2) AS nps
FROM silver.care_contacts GROUP BY ALL;

CREATE OR REFRESH MATERIALIZED VIEW gold.ki117_exposure
COMMENT 'Routers currently affected by KI-2026-117 (WiFi off after firmware 3.4.2) by region → proactive outreach / remote fix campaign.'
AS SELECT region, count(*) AS routers_affected, round(avg(remote_fix_success_rate), 2) AS remote_fix_success_rate
FROM gold.router_status WHERE known_issue_id = 'KI-2026-117' AND wifi_led = 'off' GROUP BY region;

CREATE OR REFRESH MATERIALIZED VIEW gold.ai_pilot_daily
COMMENT 'AI care pilot KPIs per day, channel and intent: containment, AI cost, human cost avoided, refunds, truck rolls avoided, CSAT.'
AS SELECT to_date(started_at) AS day, channel, primary_intent, count(*) AS interactions,
          sum(CASE WHEN resolution = 'contained' THEN 1 ELSE 0 END) AS contained, sum(CAST(multi_intent AS INT)) AS multi_intent,
          round(sum(ai_cost_eur), 4) AS ai_cost_eur, round(sum(human_cost_avoided_eur), 2) AS human_cost_avoided_eur,
          round(sum(refunded_eur), 2) AS refunded_eur, sum(CAST(truck_roll_avoided AS INT)) AS truck_rolls_avoided, round(avg(csat), 2) AS csat
FROM silver.ai_pilot_interactions GROUP BY ALL;

CREATE OR REFRESH MATERIALIZED VIEW gold.ai_pilot_steps_daily
COMMENT 'AI pilot technical/cost KPIs per day, agent and model.'
AS SELECT to_date(step_ts) AS day, agent, model, count(*) AS calls, sum(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END) AS failed_calls,
          sum(input_tokens) AS input_tokens, sum(output_tokens) AS output_tokens, round(sum(cost_eur), 4) AS cost_eur,
          round(sum(CASE WHEN status <> 'ok' THEN cost_eur ELSE 0 END), 4) AS retry_cost_eur,
          percentile_approx(latency_ms, 0.5) AS p50_latency_ms, percentile_approx(latency_ms, 0.95) AS p95_latency_ms
FROM silver.ai_pilot_steps GROUP BY ALL;

-- ------------------------------------------------------------------ Knowledge → AI Search source (streaming table, CDF)
CREATE OR REFRESH STREAMING TABLE gold.kb_chunks
COMMENT 'Search-ready chunks (section-aware) from manuals + internal KB articles. Source of the AI Search hybrid index.'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true');

-- Section-aware chunking (one chunk per manual section, with its page) computed row-wise with higher-order functions,
-- so it stays incremental inside a streaming flow. (ai_prep_search was evaluated first: it returned a single chunk for this
-- short manual, which loses section-level citations — see docs/DECISIONS.md.)
CREATE FLOW kb_chunks_from_manuals AS INSERT INTO gold.kb_chunks BY NAME
SELECT concat(doc_id, '-S', lpad(CAST(s.pos AS STRING), 2, '0')) AS chunk_id, s.pos AS chunk_position,
       concat(s.sec.title, '\n', s.sec.body) AS chunk_to_retrieve,
       concat('Document Title: ', doc_title, '\nSection Header: ', s.sec.title, '\nPage Number: ', CAST(s.sec.page AS STRING), '\n\nContent:\n', s.sec.body) AS chunk_to_embed,
       s.sec.page AS page, 'manual' AS source_type, path AS source_uri
FROM (
  SELECT path, regexp_extract(path, '([^/]+)\\.pdf$', 1) AS doc_id, 'Viewo Smart Hub 6 - user and support manual' AS doc_title,
    aggregate(
      filter(from_json(to_json(parsed:document:elements), 'ARRAY<STRUCT<type: STRING, content: STRING, bbox: ARRAY<STRUCT<page_id: INT>>>>'),
             e -> e.type IN ('text', 'section_header', 'title')),
      CAST(array() AS ARRAY<STRUCT<title: STRING, body: STRING, page: INT>>),
      (acc, e) -> CASE
        WHEN e.type = 'section_header' THEN array_append(acc, named_struct('title', e.content, 'body', '', 'page', e.bbox[0].page_id + 1))
        WHEN size(acc) = 0 THEN array(named_struct('title', 'Introduction', 'body', e.content, 'page', e.bbox[0].page_id + 1))
        ELSE array_append(slice(acc, 1, size(acc) - 1),
                          named_struct('title', acc[size(acc) - 1].title, 'body', concat_ws('\n', acc[size(acc) - 1].body, e.content), 'page', acc[size(acc) - 1].page))
      END) AS sections
  FROM STREAM(silver.knowledge_documents)
), LATERAL posexplode(sections) AS s(pos, sec);

CREATE FLOW kb_chunks_from_articles AS INSERT INTO gold.kb_chunks BY NAME
SELECT article_id AS chunk_id, 0 AS chunk_position, concat(title, '\n', body) AS chunk_to_retrieve,
       concat('Document Title: ', title, '\nSource: internal knowledge base (agents only)\n\nContent:\n', body) AS chunk_to_embed,
       CAST(NULL AS INT) AS page, 'kb_article' AS source_type, concat('kb://', article_id) AS source_uri
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/knowledge/kb_articles/', format => 'json');
