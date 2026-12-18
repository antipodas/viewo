# kpi revenue assurance by region · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 6 rows returned by the deployed system** (full output [`raw/kpi_revenue_assurance_by_region.csv`](raw/kpi_revenue_assurance_by_region.csv))

| region | customers | overcharge_eur_sample |
|---|---|---|
| Dublin | 53 | 120.86 |
| Leinster | 40 | 89.7 |
| Munster/Connacht | 33 | 84.31 |
| Cork | 21 | 49.34 |
| Limerick | 18 | 38.74 |
| Galway | 12 | 25.45 |

<details><summary>Query that produced this result</summary>

```sql
SELECT region, count(*) AS customers, round(sum(overcharge_eur_inc_vat), 2) AS overcharge_eur_sample
FROM viewo_care.gold.revenue_assurance_findings GROUP BY 1 ORDER BY 3 DESC
```
</details>
