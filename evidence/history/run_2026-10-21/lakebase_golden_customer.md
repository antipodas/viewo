# lakebase golden customer · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/lakebase_golden_customer.csv`](raw/lakebase_golden_customer.csv))

| customer_id | full_name | plan_name | unlimited_national_calls | national_id_hash | pin_hash | router_serial | router_model | line_count |
|---|---|---|---|---|---|---|---|---|
| CUST-004217 | Alex Byrne | Viewo Unlimited x4 | true | e81ce2850c21… | 83560e45ceef… | VSH6-004217 | Viewo Smart Hub 6 | 5 |

<details><summary>Query that produced this result</summary>

```sql
SELECT customer_id, full_name, plan_name, unlimited_national_calls, left(national_id_hash, 12) || '…' AS national_id_hash,
       left(pin_hash, 12) || '…' AS pin_hash, router_serial, router_model, line_count
FROM viewo_care_lakebase.serving.customer_360 WHERE customer_id = 'CUST-004217'
```
</details>
