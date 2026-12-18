# kpi containment pilot · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 4 rows returned by the deployed system** (full output [`raw/kpi_containment_pilot.csv`](raw/kpi_containment_pilot.csv))

| primary_intent | interactions | containment_pct | ai_eur_per_contact | truck_rolls_avoided |
|---|---|---|---|---|
| billing_query | 9384 | 65.1 | 0.097 | 198 |
| wifi_issue | 5747 | 64.6 | 0.032 | 517 |
| billing_dispute | 2254 | 64.2 | 0.093 | 0 |
| fibre_outage | 1469 | 63.4 | 0.032 | 0 |

<details><summary>Query that produced this result</summary>

```sql
SELECT primary_intent, sum(interactions) AS interactions, round(100 * sum(contained) / sum(interactions), 1) AS containment_pct,
       round(sum(ai_cost_eur) / sum(interactions), 3) AS ai_eur_per_contact, sum(truck_rolls_avoided) AS truck_rolls_avoided
FROM viewo_care.gold.ai_pilot_daily GROUP BY 1 ORDER BY interactions DESC
```
</details>
