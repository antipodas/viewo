# pipeline quarantine · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/pipeline_quarantine.csv`](raw/pipeline_quarantine.csv))

| quarantined_rows | ops | source_file |
|---|---|---|
| 3 | ["UPSERT"] | /Volumes/viewo_care/raw/landing/crm/customers/customers_delta_20261018.csv |

<details><summary>Query that produced this result</summary>

```sql
SELECT count(*) AS quarantined_rows, collect_set(op) AS ops, min(source_file) AS source_file FROM viewo_care.silver.customer_rejects
```
</details>
