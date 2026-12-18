# kpi containment by release · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 4 rows returned by the deployed system** (full output [`raw/kpi_containment_by_release.csv`](raw/kpi_containment_by_release.csv))

| primary_intent | period | interactions | containment_pct |
|---|---|---|---|
| billing_query | before prompt v2 | 3432 | 59.6 |
| billing_query | after prompt v2 | 5952 | 68.3 |
| wifi_issue | before prompt v2 | 2167 | 55.6 |
| wifi_issue | after prompt v2 | 3580 | 70.1 |

<details><summary>Query that produced this result</summary>

```sql
SELECT primary_intent, CASE WHEN day >= '2026-09-28' THEN 'after prompt v2' ELSE 'before prompt v2' END AS period,
       sum(interactions) AS interactions, round(100 * sum(contained) / sum(interactions), 1) AS containment_pct
FROM viewo_care.gold.ai_pilot_daily WHERE primary_intent IN ('billing_query', 'wifi_issue') GROUP BY ALL ORDER BY 1, 2 DESC
```
</details>
