# e2e lakehouse sync · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/e2e_lakehouse_sync.csv`](raw/e2e_lakehouse_sync.csv))

| claim_id | customer_id | invoice_id | amount_eur | status | created_by_agent | _pg_change_type | _timestamp |
|---|---|---|---|---|---|---|---|
| CLM-780BC212 | CUST-004217 | INV-202609-004217 | 0.55 | approved_auto_refund | billing_agent | insert | 2026-10-21T20:45:28.092 |

<details><summary>Query that produced this result</summary>

```sql
SELECT claim_id, customer_id, invoice_id, amount_eur, status, created_by_agent, _pg_change_type, _timestamp
FROM viewo_care.ops.lb_billing_claims_history WHERE claim_id IN ('CLM-780BC212') ORDER BY _timestamp
```
</details>
