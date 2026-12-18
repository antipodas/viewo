# pipeline rows written · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 43 rows returned by the deployed system** (full output [`raw/pipeline_rows_written.csv`](raw/pipeline_rows_written.csv))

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
