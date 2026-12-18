# pipeline data quality · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 11 rows returned by the deployed system** (full output [`raw/pipeline_data_quality.csv`](raw/pipeline_data_quality.csv))

| flow | expectation | passed | failed |
|---|---|---|---|
| viewo_care.silver.cdrs | positive_duration | 127476 | 25 |
| viewo_care.gold.customer_360 | has_plan | 29985 | 0 |
| viewo_care.gold.customer_360 | valid_phone | 29985 | 0 |
| viewo_care.silver.care_contacts | valid_handle_time | 19000 | 0 |
| viewo_care.silver.cdrs | non_negative_charge | 127501 | 0 |
| viewo_care.silver.cdrs | known_customer | 127501 | 0 |
| viewo_care.silver.invoices | total_matches_sections | 59970 | 0 |
| viewo_care.silver.lines | valid_line | 19201 | 0 |
| viewo_care.silver.products | positive_fee | 11378 | 0 |
| viewo_care.silver.router_events | valid_ts | 45769 | 0 |
| viewo_care.silver.router_events | valid_serial | 45769 | 0 |

<details><summary>Query that produced this result</summary>

```sql
SELECT origin.flow_name AS flow, e.name AS expectation, sum(e.passed_records) AS passed, sum(e.failed_records) AS failed
FROM event_log('00000000-0000-4000-8000-000000000009')
LATERAL VIEW explode(from_json(details:flow_progress:data_quality:expectations,
  'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) x AS e
WHERE event_type = 'flow_progress' GROUP BY 1, 2 ORDER BY failed DESC, flow
```
</details>
