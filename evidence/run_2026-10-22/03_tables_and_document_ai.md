# Medallion tables (row counts) and Document AI on a PDF bill

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Current row count of every bronze / silver / gold table, and what `ai_parse_document` + `ai_extract` read from the golden customer's PDF bill, with the bounding box of the wrongly charged line.

## Row counts per medallion table

**Result: 46 rows** (full output [`raw/table_row_counts.csv`](raw/table_row_counts.csv))

| layer | table_name | row_count |
|---|---|---|
| bronze | ai_pilot_interactions | 18854 |
| bronze | ai_pilot_steps | 119888 |
| bronze | billing_cdrs | 127501 |
| bronze | billing_invoice_lines | 147952 |
| bronze | billing_invoice_pdfs | 8 |
| bronze | billing_invoices | 59970 |
| bronze | care_contacts | 19000 |
| bronze | crm_customers_cdc | 10123 |
| bronze | crm_lines | 19201 |
| bronze | crm_products | 11378 |
| bronze | crm_switch_requests | 931 |
| bronze | knowledge_documents | 1 |
| bronze | network_telemetry | 45769 |
| gold | ai_pilot_daily | 717 |
| gold | ai_pilot_steps_daily | 225 |
| gold | billing_cdrs | 127476 |
| gold | billing_invoices | 59970 |
| gold | care_baseline_monthly | 624 |
| gold | customer_360 | 9995 |
| gold | kb_chunks | 11 |
| gold | ki117_exposure | 6 |
| gold | revenue_assurance_findings | 177 |
| gold | router_status | 6507 |
| silver | ai_pilot_interactions | 18854 |
| silver | ai_pilot_steps | 119888 |
| silver | care_contacts | 19000 |
| silver | cdrs | 127476 |
| silver | customer_rejects | 3 |
| silver | customers | 9995 |
| silver | event_log_f7ff15f2_388e_4933_a163_60b58cbd2bca | 2480 |
| silver | invoice_documents | 8 |
| silver | invoice_lines | 147952 |
| silver | invoices | 59970 |
| silver | kb_articles | 3 |
| silver | knowledge_documents | 1 |
| silver | known_issues | 2 |
| silver | lines | 19201 |
| silver | network_incidents | 2 |
| silver | price_changes | 2 |
| silver | products | 11378 |
| silver | rating_codes | 7 |
| silver | release_events | 3 |
| silver | router_events | 45769 |
| silver | routers | 6507 |
| silver | switch_requests | 931 |
| silver | tariff_plans | 6 |

<details><summary>Query that produced this result</summary>

```sql
SELECT 'bronze' AS layer, 'ai_pilot_interactions' AS table_name, count(*) AS row_count FROM viewo_care.bronze.ai_pilot_interactions
UNION ALL SELECT 'bronze' AS layer, 'ai_pilot_steps' AS table_name, count(*) AS row_count FROM viewo_care.bronze.ai_pilot_steps
UNION ALL SELECT 'bronze' AS layer, 'billing_cdrs' AS table_name, count(*) AS row_count FROM viewo_care.bronze.billing_cdrs
UNION ALL SELECT 'bronze' AS layer, 'billing_invoice_lines' AS table_name, count(*) AS row_count FROM viewo_care.bronze.billing_invoice_lines
UNION ALL SELECT 'bronze' AS layer, 'billing_invoice_pdfs' AS table_name, count(*) AS row_count FROM viewo_care.bronze.billing_invoice_pdfs
UNION ALL SELECT 'bronze' AS layer, 'billing_invoices' AS table_name, count(*) AS row_count FROM viewo_care.bronze.billing_invoices
UNION ALL SELECT 'bronze' AS layer, 'care_contacts' AS table_name, count(*) AS row_count FROM viewo_care.bronze.care_contacts
UNION ALL SELECT 'bronze' AS layer, 'crm_customers_cdc' AS table_name, count(*) AS row_count FROM viewo_care.bronze.crm_customers_cdc
UNION ALL SELECT 'bronze' AS layer, 'crm_lines' AS table_name, count(*) AS row_count FROM viewo_care.bronze.crm_lines
UNION ALL SELECT 'bronze' AS layer, 'crm_products' AS table_name, count(*) AS row_count FROM viewo_care.bronze.crm_products
UNION ALL SELECT 'bronze' AS layer, 'crm_switch_requests' AS table_name, count(*) AS row_count FROM viewo_care.bronze.crm_switch_requests
UNION ALL SELECT 'bronze' AS layer, 'knowledge_documents' AS table_name, count(*) AS row_count FROM viewo_care.bronze.knowledge_documents
UNION ALL SELECT 'bronze' AS layer, 'network_telemetry' AS table_name, count(*) AS row_count FROM viewo_care.bronze.network_telemetry
UNION ALL SELECT 'gold' AS layer, 'ai_pilot_daily' AS table_name, count(*) AS row_count FROM viewo_care.gold.ai_pilot_daily
UNION ALL SELECT 'gold' AS layer, 'ai_pilot_steps_daily' AS table_name, count(*) AS row_count FROM viewo_care.gold.ai_pilot_steps_daily
UNION ALL SELECT 'gold' AS layer, 'billing_cdrs' AS table_name, count(*) AS row_count FROM viewo_care.gold.billing_cdrs
UNION ALL SELECT 'gold' AS layer, 'billing_invoices' AS table_name, count(*) AS row_count FROM viewo_care.gold.billing_invoices
UNION ALL SELECT 'gold' AS layer, 'care_baseline_monthly' AS table_name, count(*) AS row_count FROM viewo_care.gold.care_baseline_monthly
UNION ALL SELECT 'gold' AS layer, 'customer_360' AS table_name, count(*) AS row_count FROM viewo_care.gold.customer_360
UNION ALL SELECT 'gold' AS layer, 'kb_chunks' AS table_name, count(*) AS row_count FROM viewo_care.gold.kb_chunks
UNION ALL SELECT 'gold' AS layer, 'ki117_exposure' AS table_name, count(*) AS row_count FROM viewo_care.gold.ki117_exposure
UNION ALL SELECT 'gold' AS layer, 'revenue_assurance_findings' AS table_name, count(*) AS row_count FROM viewo_care.gold.revenue_assurance_findings
UNION ALL SELECT 'gold' AS layer, 'router_status' AS table_name, count(*) AS row_count FROM viewo_care.gold.router_status
UNION ALL SELECT 'silver' AS layer, 'ai_pilot_interactions' AS table_name, count(*) AS row_count FROM viewo_care.silver.ai_pilot_interactions
UNION ALL SELECT 'silver' AS layer, 'ai_pilot_steps' AS table_name, count(*) AS row_count FROM viewo_care.silver.ai_pilot_steps
UNION ALL SELECT 'silver' AS layer, 'care_contacts' AS table_name, count(*) AS row_count FROM viewo_care.silver.care_contacts
UNION ALL SELECT 'silver' AS layer, 'cdrs' AS table_name, count(*) AS row_count FROM viewo_care.silver.cdrs
UNION ALL SELECT 'silver' AS layer, 'customer_rejects' AS table_name, count(*) AS row_count FROM viewo_care.silver.customer_rejects
UNION ALL SELECT 'silver' AS layer, 'customers' AS table_name, count(*) AS row_count FROM viewo_care.silver.customers
UNION ALL SELECT 'silver' AS layer, 'event_log_f7ff15f2_388e_4933_a163_60b58cbd2bca' AS table_name, count(*) AS row_count FROM viewo_care.silver.event_log_f7ff15f2_388e_4933_a163_60b58cbd2bca
UNION ALL SELECT 'silver' AS layer, 'invoice_documents' AS table_name, count(*) AS row_count FROM viewo_care.silver.invoice_documents
UNION ALL SELECT 'silver' AS layer, 'invoice_lines' AS table_name, count(*) AS row_count FROM viewo_care.silver.invoice_lines
UNION ALL SELECT 'silver' AS layer, 'invoices' AS table_name, count(*) AS row_count FROM viewo_care.silver.invoices
UNION ALL SELECT 'silver' AS layer, 'kb_articles' AS table_name, count(*) AS row_count FROM viewo_care.silver.kb_articles
UNION ALL SELECT 'silver' AS layer, 'knowledge_documents' AS table_name, count(*) AS row_count FROM viewo_care.silver.knowledge_documents
UNION ALL SELECT 'silver' AS layer, 'known_issues' AS table_name, count(*) AS row_count FROM viewo_care.silver.known_issues
UNION ALL SELECT 'silver' AS layer, 'lines' AS table_name, count(*) AS row_count FROM viewo_care.silver.lines
UNION ALL SELECT 'silver' AS layer, 'network_incidents' AS table_name, count(*) AS row_count FROM viewo_care.silver.network_incidents
UNION ALL SELECT 'silver' AS layer, 'price_changes' AS table_name, count(*) AS row_count FROM viewo_care.silver.price_changes
UNION ALL SELECT 'silver' AS layer, 'products' AS table_name, count(*) AS row_count FROM viewo_care.silver.products
UNION ALL SELECT 'silver' AS layer, 'rating_codes' AS table_name, count(*) AS row_count FROM viewo_care.silver.rating_codes
UNION ALL SELECT 'silver' AS layer, 'release_events' AS table_name, count(*) AS row_count FROM viewo_care.silver.release_events
UNION ALL SELECT 'silver' AS layer, 'router_events' AS table_name, count(*) AS row_count FROM viewo_care.silver.router_events
UNION ALL SELECT 'silver' AS layer, 'routers' AS table_name, count(*) AS row_count FROM viewo_care.silver.routers
UNION ALL SELECT 'silver' AS layer, 'switch_requests' AS table_name, count(*) AS row_count FROM viewo_care.silver.switch_requests
UNION ALL SELECT 'silver' AS layer, 'tariff_plans' AS table_name, count(*) AS row_count FROM viewo_care.silver.tariff_plans
ORDER BY layer, table_name
```
</details>


## Document AI on the golden customer's September PDF bill

**Result: 1 row** (full output [`raw/document_ai_golden_bill.csv`](raw/document_ai_golden_bill.csv))

| invoice_id | processed_at | ai_extract_version | mode | holder_on_bill | total_eur | charged_call_to | charged_ex_vat_eur | confidence | citation_bbox_of_that_line |
|---|---|---|---|---|---|---|---|---|---|
| INV-202609-004217 | 2026-10-21T18:08:27.589Z | 2.1 | precision | Alex Byrne-Kelly | 107.52 | 014785523 | 0.45 | 0.98 | {"bbox":[{"coord":[154,802,1499,875],"page_id":1}],"id":4} |

<details><summary>Query that produced this result</summary>

```sql
SELECT invoice_id, processed_at, extracted:metadata:version::string AS ai_extract_version, extracted:metadata:mode::string AS mode,
       extracted:response:account_holder:value::string AS holder_on_bill, extracted:response:total_eur:value::string AS total_eur,
       extracted:response:out_of_bundle_calls[0]:number_called:value::string AS charged_call_to,
       extracted:response:out_of_bundle_calls[0]:amount_ex_vat_eur:value::string AS charged_ex_vat_eur,
       extracted:response:out_of_bundle_calls[0]:amount_ex_vat_eur:confidence_score::string AS confidence,
       to_json(extracted:metadata:citations[4]) AS citation_bbox_of_that_line
FROM viewo_care.silver.invoice_documents WHERE invoice_id = 'INV-202609-004217'
```
</details>

