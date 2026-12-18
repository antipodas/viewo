-- =====================================================================================
-- SILVER · cleaned, typed, de-duplicated, quality-checked. Expectations make data quality visible
-- in the pipeline event log (dropped rows are counted, never silently lost).
-- =====================================================================================

-- ---------------------------------------------------------------- CRM: customers (AUTO CDC, SCD type 1)
-- The raw security PIN and national ID (DNI) never leave bronze: silver keeps only SHA-256 hashes — the DNI hash to identify
-- the caller, the salted PIN hash to verify them.
CREATE TEMPORARY VIEW customers_changes AS
SELECT customer_id, first_name, last_name, concat(first_name, ' ', last_name) AS full_name, email, phone_main,
       sha2(upper(regexp_replace(national_id, '[^0-9A-Za-z]', '')), 256) AS national_id_hash,
       sha2(concat(customer_id, ':', security_pin), 256) AS pin_hash,
       year(to_date(date_of_birth)) AS birth_year, segment, plan_id, city, region, eircode, left(eircode, 3) AS eircode_prefix,
       tenure_months, value_tier, preferred_channel, nps_last, churn_risk_score,
       right(iban, 4) AS iban_last4, bank_name, op, updated_at
FROM STREAM(bronze.crm_customers_cdc)
WHERE customer_id IS NOT NULL;

CREATE OR REFRESH STREAMING TABLE silver.customers
COMMENT 'Current customer master (SCD1 from CRM change extracts). No raw PIN or DNI (hashes only), no full IBAN, no date of birth.'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true');

CREATE FLOW customers_cdc AS AUTO CDC INTO silver.customers
FROM STREAM(customers_changes)
KEYS (customer_id)
APPLY AS DELETE WHEN op = 'DELETE'
SEQUENCE BY updated_at
COLUMNS * EXCEPT (op)
STORED AS SCD TYPE 1;

CREATE OR REFRESH MATERIALIZED VIEW silver.customer_rejects
COMMENT 'Data-quality quarantine: CRM change rows without a business key.'
AS SELECT source_file, op, updated_at, ingested_at FROM bronze.crm_customers_cdc WHERE customer_id IS NULL;

CREATE OR REFRESH STREAMING TABLE silver.lines (
  CONSTRAINT valid_line EXPECT (line_id IS NOT NULL AND customer_id IS NOT NULL) ON VIOLATION DROP ROW
) AS SELECT line_id, customer_id, msisdn, line_type, plan_id, status FROM STREAM(bronze.crm_lines);

CREATE OR REFRESH STREAMING TABLE silver.products (
  CONSTRAINT positive_fee EXPECT (monthly_fee_eur >= 0) ON VIOLATION DROP ROW
) AS SELECT customer_id, product_code, product_name, monthly_fee_eur FROM STREAM(bronze.crm_products);

-- ---------------------------------------------------------------- Billing reference data (small, batch)
CREATE OR REFRESH MATERIALIZED VIEW silver.tariff_plans
COMMENT 'Tariff catalogue.'
AS SELECT * FROM read_files('/Volumes/${catalog}/raw/landing/billing/tariff_plans/', format => 'json');

CREATE OR REFRESH MATERIALIZED VIEW silver.rating_codes
COMMENT 'Rating (tariffication) codes from the rating engine, including legacy codes.'
AS SELECT * FROM read_files('/Volumes/${catalog}/raw/landing/billing/rating_codes/', format => 'csv', header => true,
  schemaHints => 'billable_on_unlimited BOOLEAN');

CREATE OR REFRESH MATERIALIZED VIEW silver.price_changes
COMMENT 'Customer-notified price changes (e.g. annual CPI adjustment).'
AS SELECT change_id, product_code, split(plan_ids, ',') AS plan_ids, delta_eur, to_date(effective_date) AS effective_date,
          to_date(notified_on) AS notified_on, reason
FROM read_files('/Volumes/${catalog}/raw/landing/billing/price_changes/', format => 'csv', header => true, schemaHints => 'delta_eur DOUBLE');

-- ---------------------------------------------------------------- Billing transactional
CREATE OR REFRESH STREAMING TABLE silver.cdrs (
  CONSTRAINT positive_duration EXPECT (duration_s > 0) ON VIOLATION DROP ROW,
  CONSTRAINT known_customer EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT non_negative_charge EXPECT (charge_eur_ex_vat >= 0)
)
COMMENT 'Rated call detail records.'
CLUSTER BY (customer_id)
AS SELECT cdr_id, line_id, customer_id, msisdn, call_start, duration_s, destination_type, called_number, rating_code, charge_eur_ex_vat,
          date_format(call_start, 'yyyy-MM') AS billing_period
FROM STREAM(bronze.billing_cdrs);

CREATE OR REFRESH STREAMING TABLE silver.invoices (
  CONSTRAINT total_matches_sections EXPECT (abs(total_eur - (connectivity_eur + tv_eur + mobile_eur + usage_eur + other_fees_eur + promotions_eur)) < 0.02)
)
CLUSTER BY (customer_id)
AS SELECT invoice_id, customer_id, billing_period, to_date(period_start) AS period_start, to_date(period_end) AS period_end,
          to_date(issue_date) AS issue_date, to_date(due_date) AS due_date, connectivity_eur, tv_eur, mobile_eur, usage_eur,
          other_fees_eur, promotions_eur, total_eur, vat_eur, currency, status
FROM STREAM(bronze.billing_invoices);

CREATE OR REFRESH STREAMING TABLE silver.invoice_lines
CLUSTER BY (invoice_id)
AS SELECT invoice_id, customer_id, section, concept, amount_eur, amount_ex_vat_eur, phone_line FROM STREAM(bronze.billing_invoice_lines);

-- ---------------------------------------------------------------- Document AI: bills (PDF → structured, with citations)
CREATE OR REFRESH STREAMING TABLE silver.invoice_documents
COMMENT 'Customer bills parsed with ai_parse_document and extracted with ai_extract (citations + confidence). Page images in the artifacts volume.'
AS SELECT path, regexp_extract(path, '(INV-[0-9]+-[0-9]+)\\.pdf', 1) AS invoice_id, parsed,
  ai_extract(parsed,
    '{
      "invoice_number": {"type": "string", "description": "Bill number in the header, e.g. INV-202609-004217"},
      "issue_date": {"type": "string", "description": "Issue date, ISO YYYY-MM-DD"},
      "account_holder": {"type": "string", "description": "Name after Account holder:"},
      "plan_name": {"type": "string"},
      "total_eur": {"type": "number", "description": "Total to pay, VAT included"},
      "connectivity_eur": {"type": "number"}, "tv_eur": {"type": "number"}, "mobile_eur": {"type": "number"},
      "usage_eur": {"type": "number", "description": "Usage outside your bundle, VAT included"},
      "promotions_eur": {"type": "number", "description": "Promotions and discounts (negative)"},
      "out_of_bundle_calls": {"type": "array", "description": "Rows of the Calls outside your bundle table on page 2",
        "items": {"type": "object", "properties": {
          "date": {"type": "string"}, "time": {"type": "string"}, "from_line": {"type": "string"},
          "number_called": {"type": "string"}, "duration": {"type": "string"}, "amount_ex_vat_eur": {"type": "number"}}}}
    }',
    map('version', '2.1', 'mode', 'precision', 'enableCitations', 'true', 'enableConfidenceScores', 'true',
        'instructions', 'Viewo Telecom customer bills. Amounts in euro. Discounts are negative.')) AS extracted,
  current_timestamp() AS processed_at
FROM (
  SELECT path, ai_parse_document(content, map('version', '2.0', 'imageOutputPath', '/Volumes/${catalog}/raw/artifacts/invoice_pages/',
                                             'descriptionElementTypes', '')) AS parsed
  FROM STREAM(bronze.billing_invoice_pdfs)
);

-- ---------------------------------------------------------------- Network (OSS)
CREATE OR REFRESH MATERIALIZED VIEW silver.routers
AS SELECT router_serial, customer_id, eircode, left(eircode, 3) AS eircode_prefix, region, model, firmware_version AS provisioned_firmware,
          to_date(installed_on) AS installed_on
FROM read_files('/Volumes/${catalog}/raw/landing/network/routers/', format => 'csv', header => true);

CREATE OR REFRESH MATERIALIZED VIEW silver.known_issues
AS SELECT * FROM read_files('/Volumes/${catalog}/raw/landing/network/known_issues/', format => 'json');

CREATE OR REFRESH MATERIALIZED VIEW silver.network_incidents
AS SELECT incident_id, region, eircode_prefix, type, to_timestamp(started_at) AS started_at, to_timestamp(resolved_at) AS resolved_at,
          affected_customers_est, status, description
FROM read_files('/Volumes/${catalog}/raw/landing/network/incidents/', format => 'csv', header => true,
  schemaHints => 'affected_customers_est INT, resolved_at STRING');

CREATE OR REFRESH STREAMING TABLE silver.router_events (
  CONSTRAINT valid_serial EXPECT (router_serial RLIKE '^VSH[56]-[0-9]{6}$') ON VIOLATION DROP ROW,
  CONSTRAINT valid_ts EXPECT (event_ts IS NOT NULL) ON VIOLATION DROP ROW
)
CLUSTER BY (router_serial)
AS SELECT router_serial, event_ts, event_type, power_led, fibre_led, wifi_led, wifi_clients, firmware_version, detail
FROM STREAM(bronze.network_telemetry);

CREATE OR REFRESH STREAMING TABLE silver.switch_requests (
  CONSTRAINT known_customer EXPECT (customer_id IS NOT NULL) ON VIOLATION DROP ROW
) COMMENT 'Requests to switch operator: label of the churn propensity model (notebooks/04_churn_model.py).'
AS SELECT request_id, customer_id, requested_at, requested_via, gaining_operator, status
FROM STREAM(bronze.crm_switch_requests);

-- ---------------------------------------------------------------- Care + AI pilot
CREATE OR REFRESH STREAMING TABLE silver.care_contacts (
  CONSTRAINT valid_handle_time EXPECT (handle_time_s BETWEEN 30 AND 14400) ON VIOLATION DROP ROW
) AS SELECT contact_id, customer_id, to_timestamp(contact_ts) AS contact_ts, channel, reason, handled_by, handle_time_s, transfers,
            resolved_first_contact, repeat_within_7d, truck_roll, truck_roll_cost_eur, contact_cost_eur, csat, nps
FROM STREAM(bronze.care_contacts);

CREATE OR REFRESH STREAMING TABLE silver.ai_pilot_interactions
AS SELECT interaction_id, to_timestamp(started_at) AS started_at, channel, primary_intent, multi_intent, resolution, handle_time_s,
          ai_cost_eur, human_cost_avoided_eur, refunded_eur, truck_roll_avoided, csat, source
FROM STREAM(bronze.ai_pilot_interactions);

CREATE OR REFRESH STREAMING TABLE silver.ai_pilot_steps
AS SELECT interaction_id, to_timestamp(step_ts) AS step_ts, agent, step_type, model, input_tokens, output_tokens, latency_ms, status, cost_eur
FROM STREAM(bronze.ai_pilot_steps);

CREATE OR REFRESH MATERIALIZED VIEW silver.release_events
AS SELECT to_date(release_date) AS release_date, asset, version, note
FROM read_files('/Volumes/${catalog}/raw/landing/ai_ops/releases/', format => 'csv', header => true);

-- ---------------------------------------------------------------- Knowledge (parse once, incrementally)
CREATE OR REFRESH STREAMING TABLE silver.knowledge_documents
COMMENT 'Support manuals parsed with ai_parse_document (layout-aware elements + page images).'
AS SELECT path, ai_parse_document(content, map('version', '2.0', 'imageOutputPath', '/Volumes/${catalog}/raw/artifacts/manual_pages/',
                                              'descriptionElementTypes', '')) AS parsed,
          current_timestamp() AS parsed_at
FROM STREAM(bronze.knowledge_documents);

CREATE OR REFRESH MATERIALIZED VIEW silver.kb_articles
AS SELECT article_id, title, body, audience, to_date(updated_on) AS updated_on
FROM read_files('/Volumes/${catalog}/raw/landing/knowledge/kb_articles/', format => 'json');
