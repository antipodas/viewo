# Lakeflow pipeline: it ran, row counts, data-quality expectations

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Pipeline `viewo-care-lakehouse` (id `00000000-0000-4000-8000-000000000009`), read from its own event log with `event_log('00000000-0000-4000-8000-000000000009')`.

## Pipeline updates

**Result: 7 rows** (full output [`raw/pipeline_updates.csv`](raw/pipeline_updates.csv))

| update_id | started | ended | final_state | flow_events |
|---|---|---|---|---|
| 00000000-0000-4000-8000-000000000001 | 2026-10-21T18:06:51.877Z | 2026-10-21T18:10:18.715Z | COMPLETED | 269 |
| 00000000-0000-4000-8000-000000000002 | 2026-10-21T18:39:45.277Z | 2026-10-21T18:41:35.012Z | COMPLETED | 223 |
| 00000000-0000-4000-8000-000000000003 | 2026-10-21T19:09:56.119Z | 2026-10-21T19:10:57.029Z | COMPLETED | 55 |
| 00000000-0000-4000-8000-000000000004 | 2026-10-21T19:11:24.068Z | 2026-10-21T19:13:16.743Z | COMPLETED | 223 |
| 00000000-0000-4000-8000-000000000005 | 2026-10-22T06:35:33.089Z | 2026-10-22T06:37:46.462Z | COMPLETED | 234 |
| 00000000-0000-4000-8000-000000000006 | 2026-10-22T06:52:00.601Z | 2026-10-22T06:54:25.219Z | COMPLETED | 235 |
| 00000000-0000-4000-8000-000000000007 | 2026-10-22T07:07:20.800Z | 2026-10-22T07:08:57.463Z | COMPLETED | 80 |

<details><summary>Query that produced this result</summary>

```sql
SELECT origin.update_id, min(timestamp) AS started, max(timestamp) AS ended,
       max_by(details:update_progress:state::string, timestamp) FILTER (WHERE event_type = 'update_progress') AS final_state,
       count_if(event_type = 'flow_progress') AS flow_events
FROM event_log('00000000-0000-4000-8000-000000000009') WHERE origin.update_id IS NOT NULL GROUP BY 1 ORDER BY started
```
</details>


## Data-quality expectations, all updates (records passed vs dropped)

**Result: 12 rows** (full output [`raw/pipeline_data_quality.csv`](raw/pipeline_data_quality.csv))

| flow | expectation | passed | failed |
|---|---|---|---|
| viewo_care.silver.cdrs | positive_duration | 127476 | 25 |
| viewo_care.gold.customer_360 | has_plan | 49975 | 0 |
| viewo_care.gold.customer_360 | valid_phone | 49975 | 0 |
| viewo_care.silver.care_contacts | valid_handle_time | 19000 | 0 |
| viewo_care.silver.cdrs | non_negative_charge | 127501 | 0 |
| viewo_care.silver.cdrs | known_customer | 127501 | 0 |
| viewo_care.silver.invoices | total_matches_sections | 59970 | 0 |
| viewo_care.silver.lines | valid_line | 19201 | 0 |
| viewo_care.silver.products | positive_fee | 11378 | 0 |
| viewo_care.silver.router_events | valid_ts | 91538 | 0 |
| viewo_care.silver.router_events | valid_serial | 91538 | 0 |
| viewo_care.silver.switch_requests | known_customer | 931 | 0 |

<details><summary>Query that produced this result</summary>

```sql
SELECT origin.flow_name AS flow, e.name AS expectation, sum(e.passed_records) AS passed, sum(e.failed_records) AS failed
FROM event_log('00000000-0000-4000-8000-000000000009')
LATERAL VIEW explode(from_json(details:flow_progress:data_quality:expectations,
  'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) x AS e
WHERE event_type = 'flow_progress' GROUP BY 1, 2 ORDER BY failed DESC, flow
```
</details>


## Rows written per flow in the first full update

**Result: 43 rows** (full output [`raw/pipeline_rows_written.csv`](raw/pipeline_rows_written.csv))

| flow | rows_written | dropped_records |
|---|---|---|
| viewo_care.bronze.ai_pilot_interactions | 18854 | 0 |
| viewo_care.bronze.ai_pilot_steps | 119888 | 0 |
| viewo_care.bronze.billing_cdrs | 127501 | 0 |
| viewo_care.bronze.billing_invoice_lines | 147952 | 0 |
| viewo_care.bronze.billing_invoice_pdfs | 8 | 0 |
| viewo_care.bronze.billing_invoices | 59970 | 0 |
| viewo_care.bronze.care_contacts | 19000 | 0 |
| viewo_care.bronze.crm_customers_cdc | 10123 | 0 |
| viewo_care.bronze.crm_lines | 19201 | 0 |
| viewo_care.bronze.crm_products | 11378 | 0 |
| viewo_care.bronze.knowledge_documents | 1 | 0 |
| viewo_care.bronze.network_telemetry | 45769 | 0 |
| viewo_care.gold.ai_pilot_daily | 717 | 0 |
| viewo_care.gold.ai_pilot_steps_daily | 225 | 0 |
| viewo_care.gold.billing_cdrs | 127476 | 0 |
| viewo_care.gold.billing_invoices | 59970 | 0 |
| viewo_care.gold.care_baseline_monthly | 624 | 0 |
| viewo_care.gold.customer_360 | 9995 | 0 |
| viewo_care.gold.ki117_exposure | 6 | 0 |
| viewo_care.gold.revenue_assurance_findings | 177 | 0 |
| viewo_care.gold.router_status | 6507 | 0 |
| viewo_care.silver.ai_pilot_interactions | 18854 | 0 |
| viewo_care.silver.ai_pilot_steps | 119888 | 0 |
| viewo_care.silver.care_contacts | 19000 | 0 |
| viewo_care.silver.cdrs | 127476 | 25 |
| viewo_care.silver.customer_rejects | 3 | 0 |
| viewo_care.silver.invoice_documents | 8 | 0 |
| viewo_care.silver.invoice_lines | 147952 | 0 |
| viewo_care.silver.invoices | 59970 | 0 |
| viewo_care.silver.kb_articles | 3 | 0 |
| viewo_care.silver.kb_chunks_from_articles | 3 | 0 |
| viewo_care.silver.kb_chunks_from_manuals | 8 | 0 |
| viewo_care.silver.knowledge_documents | 1 | 0 |
| viewo_care.silver.known_issues | 2 | 0 |
| viewo_care.silver.lines | 19201 | 0 |
| viewo_care.silver.network_incidents | 2 | 0 |
| viewo_care.silver.price_changes | 2 | 0 |
| viewo_care.silver.products | 11378 | 0 |
| viewo_care.silver.rating_codes | 7 | 0 |
| viewo_care.silver.release_events | 3 | 0 |
| viewo_care.silver.router_events | 45769 | 0 |
| viewo_care.silver.routers | 6507 | 0 |
| viewo_care.silver.tariff_plans | 6 | 0 |

<details><summary>Query that produced this result</summary>

```sql
WITH first AS (SELECT origin.update_id AS u FROM event_log('00000000-0000-4000-8000-000000000009') WHERE event_type = 'flow_progress' ORDER BY timestamp LIMIT 1)
SELECT origin.flow_name AS flow, sum(details:flow_progress:metrics:num_output_rows::bigint) AS rows_written,
       sum(details:flow_progress:data_quality:dropped_records::bigint) AS dropped_records
FROM event_log('00000000-0000-4000-8000-000000000009') WHERE event_type = 'flow_progress' AND origin.update_id = (SELECT u FROM first)
GROUP BY 1 HAVING rows_written IS NOT NULL ORDER BY flow
```
</details>


## Quarantine: CRM change rows without a business key (kept, not silently lost)

**Result: 1 row** (full output [`raw/pipeline_quarantine.csv`](raw/pipeline_quarantine.csv))

| quarantined_rows | ops | source_file |
|---|---|---|
| 3 | ["UPSERT"] | /Volumes/viewo_care/raw/landing/crm/customers/customers_delta_20261018.csv |

<details><summary>Query that produced this result</summary>

```sql
SELECT count(*) AS quarantined_rows, collect_set(op) AS ops, min(source_file) AS source_file FROM viewo_care.silver.customer_rejects
```
</details>

