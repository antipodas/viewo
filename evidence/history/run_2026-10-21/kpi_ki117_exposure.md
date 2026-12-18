# kpi ki117 exposure · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 6 rows returned by the deployed system** (full output [`raw/kpi_ki117_exposure.csv`](raw/kpi_ki117_exposure.csv))

| region | routers_affected | remote_fix_success_rate | total_sample | total_company_wide |
|---|---|---|---|---|
| Dublin | 16 | 0.92 | 55 | 7700 |
| Leinster | 15 | 0.92 | 55 | 7700 |
| Cork | 11 | 0.92 | 55 | 7700 |
| Munster/Connacht | 5 | 0.92 | 55 | 7700 |
| Galway | 5 | 0.92 | 55 | 7700 |
| Limerick | 3 | 0.92 | 55 | 7700 |

<details><summary>Query that produced this result</summary>

```sql
SELECT region, routers_affected, remote_fix_success_rate, sum(routers_affected) OVER () AS total_sample,
       sum(routers_affected) OVER () * 140 AS total_company_wide FROM viewo_care.gold.ki117_exposure ORDER BY routers_affected DESC
```
</details>
