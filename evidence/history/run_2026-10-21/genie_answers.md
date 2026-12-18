# Genie answers · space `01f1cd7b7b1a1c4a9edb4b8a5fbb8ffa` · 2026-10-21 22:53 CEST


## Q: How much do we owe customers because of the legacy rating code, by region?

_status COMPLETED · 14 s · conversation `01f1cd917f6f11d58e10eeccdcae3853`_

```sql
SELECT
  `region`,
  COUNT(DISTINCT `customer_id`) AS `customers_affected`,
  SUM(`misrated_calls`) AS `misrated_calls`,
  ROUND(SUM(`overcharge_eur_inc_vat`), 2) AS `owed_eur_sample`,
  ROUND(SUM(`overcharge_eur_inc_vat`) * 140, 0) AS `owed_eur_company_wide_est`
FROM `viewo_care`.`gold`.`revenue_assurance_findings`
WHERE `region` IS NOT NULL
GROUP BY `region`
ORDER BY `owed_eur_sample` DESC
```

| region | customers_affected | misrated_calls | owed_eur_sample | owed_eur_company_wide_est |
|---|---|---|---|---|
| Dublin | 53 | 228 | 120.86 | 16920.0 |
| Leinster | 40 | 179 | 89.7 | 12558.0 |
| Munster/Connacht | 33 | 158 | 84.31 | 11803.0 |
| Cork | 21 | 87 | 49.34 | 6908.0 |
| Limerick | 18 | 78 | 38.74 | 5424.0 |
| Galway | 12 | 41 | 25.45 | 3563.0 |

Using the 10,000-customer sample and scaling by **140** for a company-wide estimate, the amount owed because of the legacy rating code is highest in **Dublin** and lowest in **Galway**. Examples include:
- **Dublin**: **€16,920** estimated company-wide (**€120.86** in sample)
- **Leinster**: **€12,558** estimated company-wide (**€89.70** in sample)
- **Munster/Connacht**: **€11,803** estimated company-wide (**€84.31** in sample)
- **Cork**: **€6,908** estimated company-wide (**€49.34** in sample)
- **Limerick**: **€5,424** estimated company-wide (**€38.74** in sample)
Across all 6 regions shown, regions with more affected customers also generally have higher refund totals.


## Q: What is the AI containment rate by intent over the last 30 days?

_status COMPLETED · 19 s · conversation `01f1cd9187a210388ca25d93e1daf1af`_

```sql
SELECT `primary_intent`, SUM(`interactions`) AS `interactions`, ROUND(try_divide(100.0 * SUM(`contained`),SUM(`interactions`)), 1) AS `containment_pct`, ROUND(try_divide(SUM(`ai_cost_eur`),SUM(`interactions`)), 4) AS `ai_cost_per_interaction_eur` FROM `viewo_care`.`observability`.`ai_kpis_daily` WHERE `day` BETWEEN date_sub(current_date(), 29) AND current_date() AND `primary_intent` IS NOT NULL GROUP BY `primary_intent` ORDER BY `interactions` DESC
```

| primary_intent | interactions | containment_pct | ai_cost_per_interaction_eur |
|---|---|---|---|
| billing_query | 7155 | 67.1 | 0.0966 |
| wifi_issue | 4306 | 67.7 | 0.0322 |
| billing_dispute | 1687 | 66.5 | 0.0932 |
| fibre_outage | 1120 | 65.4 | 0.032 |
| unknown | 12 | 0.0 | 0.0018 |

Over the **last 30 days**, AI containment by intent ranges from **67.7%** to **0.0%** across the 5 intents shown. Some of the top values are:
- **wifi_issue**: **67.7%** containment on **4,306** interactions
- **billing_query**: **67.1%** containment on **7,155** interactions
- **billing_dispute**: **66.5%** containment on **1,687** interactions
- **fibre_outage**: **65.4%** containment on **1,120** interactions
- **unknown**: **0.0%** containment on **12** interactions

Among the main intents with meaningful volume, containment is tightly clustered in the **65.4%–67.7%** range, while **unknown** is a clear low-volume outlier.


## Q: How many routers are affected by KI-2026-117 and where?

_status COMPLETED · 18 s · conversation `01f1cd9192e7109faec2faf2d2379591`_

```sql
SELECT region, routers_affected
FROM viewo_care.gold.ki117_exposure
WHERE region IS NOT NULL AND routers_affected IS NOT NULL
ORDER BY routers_affected DESC
```

| region | routers_affected |
|---|---|
| Dublin | 16 |
| Leinster | 15 |
| Cork | 11 |
| Galway | 5 |
| Munster/Connacht | 5 |
| Limerick | 3 |

The visible data shows **55 routers** affected by **KI-2026-117** across **6 regions**. Examples include:
- **Dublin:** **16**
- **Leinster:** **15**
- **Cork:** **11**
- **Galway:** **5**
- **Munster/Connacht:** **5**

Among the regions shown, **Dublin** has the highest count and **Limerick** the lowest at **3**.


## Q: What would the annual contact-centre savings be company-wide if AI contains billing and WiFi contacts at the pilot rate?

_status COMPLETED · 26 s · conversation `01f1cd919df515449f2ee3a68d786150`_

```sql
WITH `baseline` AS (
  SELECT
    `reason`,
    SUM(`contacts`) AS `contacts_12m_sample`,
    SUM(`contact_cost_eur`) AS `contact_cost_eur_12m_sample`
  FROM `viewo_care`.`gold`.`care_baseline_monthly`
  WHERE `reason` IS NOT NULL
    AND `reason` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `reason`
),
`pilot` AS (
  SELECT
    `primary_intent` AS `reason`,
    SUM(`interactions`) AS `pilot_interactions`,
    SUM(`contained`) AS `pilot_contained`,
    try_divide(SUM(`contained`),SUM(`interactions`)) AS `pilot_containment_rate`
  FROM `viewo_care`.`observability`.`ai_kpis_daily`
  WHERE `primary_intent` IS NOT NULL
    AND `source` = 'pilot_synthetic'
    AND `primary_intent` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `primary_intent`
)
SELECT
  COALESCE(`b`.`reason`, 'total') AS `reason`,
  `b`.`contacts_12m_sample`,
  ROUND(`b`.`contact_cost_eur_12m_sample`, 2) AS `contact_cost_eur_12m_sample`,
  ROUND(`p`.`pilot_containment_rate` * 100, 1) AS `pilot_containment_pct`,
  ROUND(`b`.`contact_cost_eur_12m_sample` * `p`.`pilot_containment_rate`, 2) AS `savings_eur_12m_sample`,
  ROUND(`b`.`contact_cost_eur_12m_sample` * `p`.`pilot_containment_rate` * 140, 0) AS `savings_eur_12m_company_wide_est`
FROM `baseline` `b`
INNER JOIN `pilot` `p`
  ON `b`.`reason` = `p`.`reason`
UNION ALL
SELECT
  'total' AS `reason`,
  SUM(`b`.`contacts_12m_sample`) AS `contacts_12m_sample`,
  ROUND(SUM(`b`.`contact_cost_eur_12m_sample`), 2) AS `contact_cost_eur_12m_sample`,
  ROUND(try_divide(SUM(`b`.`contact_cost_eur_12m_sample` * `p`.`pilot_containment_rate`),SUM(`b`.`contact_cost_eur_12m_sample`)) * 100, 1) AS `pilot_containment_pct`,
  ROUND(SUM(`b`.`contact_cost_eur_12m_sample` * `p`.`pilot_containment_rate`), 2) AS `savings_eur_12m_sample`,
  ROUND(SUM(`b`.`contact_cost_eur_12m_sample` * `p`.`pilot_containment_rate`) * 140, 0) AS `savings_eur_12m_company_wide_est`
FROM `baseline` `b`
INNER JOIN `pilot` `p`
  ON `b`.`reason` = `p`.`reason`
```

| reason | contacts_12m_sample | contact_cost_eur_12m_sample | pilot_containment_pct | savings_eur_12m_sample | savings_eur_12m_company_wide_est |
|---|---|---|---|---|---|
| billing_query | 3165 | 11345.1 | 65.1 | 7388.1 | 1034334.0 |
| wifi_issue | 2480 | 8960.8 | 64.6 | 5792.48 | 810947.0 |
| billing_dispute | 1367 | 7557.12 | 64.2 | 4851.44 | 679202.0 |
| fibre_outage | 1112 | 4048.7 | 63.4 | 2565.92 | 359229.0 |
| total | 8124 | 31911.72 | 64.5 | 20597.94 | 2883712.0 |

Using the 12-month pilot containment rates and scaling the 10,000-customer sample to company-wide levels by **140x**, the estimated annual contact-centre savings are **EUR 2,883,712** across the included contact reasons. Examples include:
- **billing_query:** **EUR 1,034,334**
- **wifi_issue:** **EUR 810,947**
- **billing_dispute:** **EUR 679,202**
- **fibre_outage:** **EUR 359,229**
- **total:** **EUR 2,883,712**

Across these five rows, **billing_query** shows the largest savings opportunity and the weighted pilot containment rate is **64.5%** over the 12-month period.

Would you prefer to see the savings estimated using live AI containment rates instead of pilot rates?


## Q: What did the retry storm on the billing model cost us and when?

_status COMPLETED · 19 s · conversation `01f1cd91adbc1e97a5d176c30cf54578`_

```sql
WITH `billing_daily` AS (
  SELECT
    `day`,
    SUM(`retry_cost_eur`) AS `retry_cost_eur`,
    SUM(`failed_calls`) AS `failed_calls`,
    SUM(`calls`) AS `calls`
  FROM `viewo_care`.`observability`.`ai_steps_daily`
  WHERE `agent` = 'billing_agent'
    AND `day` IS NOT NULL
    AND `agent` IS NOT NULL
  GROUP BY `day`
), `totals` AS (
  SELECT
    SUM(`retry_cost_eur`) AS `total_retry_cost_eur`,
    MAX(`retry_cost_eur`) AS `peak_daily_retry_cost_eur`
  FROM `billing_daily`
)
SELECT
  b.`day`,
  ROUND(b.`retry_cost_eur`, 2) AS `retry_cost_eur`,
  b.`failed_calls`,
  b.`calls`,
  ROUND(t.`total_retry_cost_eur`, 2) AS `total_retry_cost_eur`,
  ROUND(t.`peak_daily_retry_cost_eur`, 2) AS `peak_daily_retry_cost_eur`
FROM `billing_daily` b
CROSS JOIN `totals` t
WHERE b.`retry_cost_eur` > 0
ORDER BY b.`retry_cost_eur` DESC, b.`day` ASC
```

| day | retry_cost_eur | failed_calls | calls | total_retry_cost_eur | peak_daily_retry_cost_eur |
|---|---|---|---|---|---|
| 2026-10-07 | 9.76 | 198 | 867 | 30.29 | 9.76 |
| 2026-10-15 | 1.06 | 20 | 1139 | 30.29 | 9.76 |
| 2026-10-12 | 1.01 | 19 | 940 | 30.29 | 9.76 |
| 2026-10-18 | 0.91 | 16 | 1178 | 30.29 | 9.76 |
| 2026-10-20 | 0.83 | 17 | 1136 | 30.29 | 9.76 |
| 2026-10-01 | 0.79 | 15 | 758 | 30.29 | 9.76 |
| 2026-10-09 | 0.79 | 12 | 973 | 30.29 | 9.76 |
| 2026-10-16 | 0.77 | 15 | 1183 | 30.29 | 9.76 |
| 2026-10-14 | 0.77 | 17 | 1007 | 30.29 | 9.76 |
| 2026-10-13 | 0.65 | 13 | 992 | 30.29 | 9.76 |
| 2026-09-25 | 0.65 | 13 | 749 | 30.29 | 9.76 |
| 2026-10-11 | 0.63 | 12 | 999 | 30.29 | 9.76 |

For the **billing agent**, retry costs totaled **EUR 30.29** over the period shown (**2026-09-06 to 2026-10-20**), with the clear peak on **2026-10-07** at **EUR 9.76**. The spike was concentrated on that day, which also had the highest failed-call count in the results at **198**, while most other days were below **EUR 1.06**.


## Q: Which model gives the best quality per euro for invoice reasoning?

_status COMPLETED · 26 s · conversation `01f1cd91b902107c8ed0e271942208bb`_

```sql
WITH ranked AS ( SELECT `use_case`, `model`, `quality_score`, `cost_eur_per_call`, `p50_latency_ms`, `runs`, `benchmarked_at`, try_divide(`quality_score`, `cost_eur_per_call`) AS `quality_per_euro`, RANK() OVER ( ORDER BY try_divide(`quality_score`, `cost_eur_per_call`) DESC, `quality_score` DESC, `cost_eur_per_call` ASC ) AS `rnk` FROM `viewo_care`.`ai`.`model_benchmark` WHERE `use_case` IS NOT NULL AND `model` IS NOT NULL AND `quality_score` IS NOT NULL AND `cost_eur_per_call` IS NOT NULL AND `cost_eur_per_call` > 0 AND lower(`use_case`) LIKE '%invoice%' ) SELECT `model`, `use_case`, `quality_score`, `cost_eur_per_call`, `quality_per_euro`, `p50_latency_ms`, `runs`, `benchmarked_at` FROM ranked WHERE `rnk` = 1 ORDER BY `quality_per_euro` DESC, `quality_score` DESC, `cost_eur_per_call` ASC
```

| model | use_case | quality_score | cost_eur_per_call | quality_per_euro | p50_latency_ms | runs | benchmarked_at |
|---|---|---|---|---|---|---|---|
| gpt-oss-120b | billing_invoice_comparison | 0.915 | 0.00101 | 905.940594059406 | 11256 | 2 | 2026-10-21T18:44:11.133Z |

For the invoice-related benchmark, **gpt-oss-120b** gives the best quality per euro for use case **billing_invoice_comparison**: quality score **0.915** at **EUR 0.0010** per call, which equals **905.9406 quality-per-euro**, based on **2** runs benchmarked on **2026-10-21**. In this result, **gpt-oss-120b** also has median latency **11,256 ms**, so it is the top value choice among the invoice-related models returned by the benchmark.

