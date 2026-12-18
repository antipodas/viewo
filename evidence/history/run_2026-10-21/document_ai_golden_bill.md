# document ai golden bill · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/document_ai_golden_bill.csv`](raw/document_ai_golden_bill.csv))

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
