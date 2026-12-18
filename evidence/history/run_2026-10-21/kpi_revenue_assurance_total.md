# kpi revenue assurance total · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/kpi_revenue_assurance_total.csv`](raw/kpi_revenue_assurance_total.csv))

| customers_overcharged | misrated_calls | overcharge_eur_per_month_sample | overcharge_eur_per_year_company_wide |
|---|---|---|---|
| 177 | 771 | 408.4 | 686112.0 |

<details><summary>Query that produced this result</summary>

```sql
SELECT count(DISTINCT customer_id) AS customers_overcharged, sum(misrated_calls) AS misrated_calls,
       round(sum(overcharge_eur_inc_vat), 2) AS overcharge_eur_per_month_sample,
       round(sum(overcharge_eur_inc_vat) * 140 * 12) AS overcharge_eur_per_year_company_wide
FROM viewo_care.gold.revenue_assurance_findings WHERE billing_period = (SELECT max(billing_period) FROM viewo_care.gold.revenue_assurance_findings)
```
</details>
