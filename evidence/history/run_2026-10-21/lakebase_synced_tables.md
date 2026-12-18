# lakebase synced tables · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 4 rows returned by the deployed system** (full output [`raw/lakebase_synced_tables.csv`](raw/lakebase_synced_tables.csv))

| synced_table | row_count |
|---|---|
| customer_360 | 9995 |
| billing_invoices | 59970 |
| billing_cdrs | 127476 |
| router_status | 6507 |

<details><summary>Query that produced this result</summary>

```sql
SELECT 'customer_360' AS synced_table, count(*) AS row_count FROM viewo_care_lakebase.serving.customer_360
UNION ALL SELECT 'billing_invoices', count(*) FROM viewo_care_lakebase.serving.billing_invoices
UNION ALL SELECT 'billing_cdrs', count(*) FROM viewo_care_lakebase.serving.billing_cdrs
UNION ALL SELECT 'router_status', count(*) FROM viewo_care_lakebase.serving.router_status
```
</details>
