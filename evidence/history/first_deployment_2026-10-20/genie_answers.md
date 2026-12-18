> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Genie agent answers · 2026-10-20 18:13

Space `01f1cc92c3cf1acd933ec268d24837a4` (Viewo · Care & Revenue Assurance Genie)


## Q: How much do we owe customers because of the legacy rating code, by region? Also give the company-wide estimate.

_status COMPLETED · 20s_

```sql
SELECT `region`, COUNT(DISTINCT `customer_id`) AS `customers_affected`, SUM(`misrated_calls`) AS `misrated_calls`, ROUND(SUM(`overcharge_eur_inc_vat`), 2) AS `owed_eur_sample`, ROUND(SUM(`overcharge_eur_inc_vat`) * 140, 0) AS `owed_eur_company_wide_est` FROM `viewo_care`.`gold`.`revenue_assurance_findings` WHERE `region` IS NOT NULL GROUP BY `region` ORDER BY `owed_eur_sample` DESC
```

| region | customers_affected | misrated_calls | owed_eur_sample | owed_eur_company_wide_est |
|---|---|---|---|---|
| Dublin | 53 | 228 | 120.86 | 16920.0 |
| Leinster | 40 | 179 | 89.7 | 12558.0 |
| Munster/Connacht | 33 | 158 | 84.31 | 11803.0 |
| Cork | 21 | 87 | 49.34 | 6908.0 |
| Limerick | 18 | 78 | 38.74 | 5424.0 |
| Galway | 12 | 41 | 25.45 | 3563.0 |

By region, the sample shows **Dublin** with the highest customer refunds owed at **EUR 120.86**, followed by **Leinster** at **EUR 89.70**, **Munster/Connacht** at **EUR 84.31**, **Cork** at **EUR 49.34**, **Limerick** at **EUR 38.74**, and **Galway** at **EUR 25.45**; using the stated 140x scaling for the 10,000-customer sample, the company-wide estimates are **EUR 16,920** for Dublin, **EUR 12,558** for Leinster, **EUR 11,803** for Munster/Connacht, **EUR 6,908** for Cork, **EUR 5,424** for Limerick, and **EUR 3,563** for Galway. Across these 6 regions, the sample total owed is **EUR 408.40**, which scales to an estimated **EUR 57,176** company-wide, with Dublin contributing the largest share.


## Q: What is the AI containment rate by intent over the last 30 days?

_status COMPLETED · 26s_

```sql
SELECT primary_intent, SUM(interactions) AS interactions, ROUND(try_divide(SUM(contained) * 100.0,SUM(interactions)), 1) AS containment_pct, ROUND(try_divide(SUM(ai_cost_eur),SUM(interactions)), 4) AS ai_cost_per_interaction_eur FROM viewo_care.observability.ai_kpis_daily WHERE day >= current_date() - INTERVAL 30 DAYS GROUP BY primary_intent ORDER BY interactions DESC
```

| primary_intent | interactions | containment_pct | ai_cost_per_interaction_eur |
|---|---|---|---|
| billing_query | 7321 | 66.8 | 0.0966 |
| wifi_issue | 4405 | 67.5 | 0.0321 |
| billing_dispute | 1739 | 66.4 | 0.0935 |
| fibre_outage | 1143 | 65.3 | 0.032 |
| unknown | 12 | 0.0 | 0.0025 |

Over the last 30 days, AI containment rates were fairly consistent across intents, ranging from 65.3% to 67.5% (excluding the negligible "unknown" category with only 12 interactions and 0.0% containment). By intent:
- **Billing query**: 7,321 interactions, **66.8%** contained, €0.0966 cost per interaction
- **WiFi issue**: 4,405 interactions, **67.5%** contained (the highest rate), €0.0321 cost per interaction
- **Billing dispute**: 1,739 interactions, **66.4%** contained, €0.0935 cost per interaction
- **Fibre outage**: 1,143 interactions, **65.3%** contained (the lowest rate), €0.0320 cost per interaction
- **Unknown**: 12 interactions, **0.0%** contained, €0.0025 cost per interaction

Billing-related intents (query and dispute) cost roughly 3x more per interaction than technical issues (WiFi and fibre), despite having similar containment rates.


## Q: How many routers are affected by KI-2026-117 and where?

_status COMPLETED · 18s_

```sql
SELECT `region`, `routers_affected`
FROM `viewo_care`.`gold`.`ki117_exposure`
WHERE `region` IS NOT NULL
  AND `routers_affected` IS NOT NULL
UNION ALL
SELECT 'TOTAL' AS `region`, SUM(`routers_affected`) AS `routers_affected`
FROM `viewo_care`.`gold`.`ki117_exposure`
WHERE `routers_affected` IS NOT NULL
```

| region | routers_affected |
|---|---|
| Dublin | 16 |
| Leinster | 15 |
| Munster/Connacht | 5 |
| Galway | 5 |
| Cork | 11 |
| Limerick | 3 |
| TOTAL | 55 |

**55 routers** are affected by **KI-2026-117** in total. Examples of where they are located include:
- **Dublin:** 16
- **Leinster:** 15
- **Cork:** 11
- **Munster/Connacht:** 5
- **Galway:** 5
The highest counts shown are in **Dublin** and **Leinster**, while **Limerick** is the lowest at 3.


## Q: What would the annual contact-centre savings be company-wide if AI contains billing and WiFi contacts at the pilot containment rate?

_status COMPLETED · 20s_

```sql
WITH pilot_rates AS (
  SELECT
    `primary_intent`,
    try_divide(SUM(`contained`),SUM(`interactions`)) AS containment_rate
  FROM `viewo_care`.`observability`.`ai_kpis_daily`
  WHERE `source` = 'pilot_synthetic'
    AND `primary_intent` IS NOT NULL
    AND `primary_intent` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `primary_intent`
), baseline_cost AS (
  SELECT
    `reason`,
    SUM(`contact_cost_eur`) AS annual_contact_cost_eur_sample
  FROM `viewo_care`.`gold`.`care_baseline_monthly`
  WHERE `reason` IS NOT NULL
    AND `reason` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `reason`
), savings_by_reason AS (
  SELECT
    b.`reason`,
    b.`annual_contact_cost_eur_sample`,
    p.`containment_rate`,
    b.`annual_contact_cost_eur_sample` * p.`containment_rate` AS annual_savings_eur_sample
  FROM baseline_cost b
  INNER JOIN pilot_rates p
    ON b.`reason` = p.`primary_intent`
)
SELECT
  ROUND(SUM(`annual_savings_eur_sample`), 2) AS `annual_savings_eur_sample`,
  ROUND(SUM(`annual_savings_eur_sample`) * 140, 0) AS `annual_savings_eur_company_wide_est`
FROM savings_by_reason
```

| annual_savings_eur_sample | annual_savings_eur_company_wide_est |
|---|---|
| 20597.94 | 2883712.0 |

Using the pilot containment rates applied to the sample’s annual billing and WiFi contact costs, the estimated **company-wide annual contact-centre savings** are **EUR 2,883,712** for the 12-month period. The underlying 10,000-customer sample shows **EUR 20,597.94** in annual savings, scaled by **140** to estimate the full business impact.

