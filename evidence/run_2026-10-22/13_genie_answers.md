# Genie agent: answers to the certified questions, with the SQL it wrote and the rows it returned

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Every sample question of the Genie space (revenue assurance, routers, business case, and the AI pilot's own cost, quality drift and churn), asked through the Genie Conversation API.

## Q: How much do we owe customers because of the legacy rating code, by region?

_status COMPLETED · 12 s · conversation `01f1cde9ea3a153395ff82ceb6661cfc`_

**Result rows:**

| region | customers_affected | misrated_calls | owed_eur_sample | owed_eur_company_wide_est |
|---|---|---|---|---|
| Dublin | 53 | 228 | 120.86 | 16920.0 |
| Leinster | 40 | 179 | 89.7 | 12558.0 |
| Munster/Connacht | 33 | 158 | 84.31 | 11803.0 |
| Cork | 21 | 87 | 49.34 | 6908.0 |
| Limerick | 18 | 78 | 38.74 | 5424.0 |
| Galway | 12 | 41 | 25.45 | 3563.0 |

<details><summary>SQL written by Genie</summary>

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
</details>

**Genie's answer:** By region, the estimated amount owed because of the legacy rating code is highest in **Dublin** at **€16,920.00** company-wide, followed by **Leinster** at **€12,558.00** and **Munster/Connacht** at **€11,803.00**. Examples include:
- **Dublin** — **€16,920.00** estimated company-wide (**€120.86** in the sample), **53** customers affected, **228** misrated calls
- **Leinster** — **€12,558.00** estimated company-wide (**€89.70** in the sample), **40** customers affected, **179** misrated calls
- **Munster/Connacht** — **€11,803.00** estimated company-wide (**€84.31** in the sample), **33** customers affected, **158** misrated calls
- **Cork** — **€6,908.00** estimated company-wide (**€49.34** in the sample), **21** customers affected, **87** misrated calls
- **Limerick** — **€5,424.00** estimated company-wide (**€38.74** in the sample), **18** customers affected, **78** misrated calls
Across all 6 regions shown, **Dublin** has both the highest refund exposure and the most affected customers, while **Galway** is the lowest at **€3,563.00** estimated company-wide.


## Q: What is the AI containment rate by intent over the last 30 days?

_status COMPLETED · 19 s · conversation `01f1cde9f1c11ec3acf2ab5ce517724b`_

**Result rows:**

| primary_intent | interactions | containment_rate_pct |
|---|---|---|
| billing_query | 6998 | 67.2 |
| wifi_issue | 4207 | 68.1 |
| billing_dispute | 1647 | 67.0 |
| fibre_outage | 1084 | 65.8 |
| unknown | 15 | 0.0 |

<details><summary>SQL written by Genie</summary>

```sql
SELECT `primary_intent`, SUM(`interactions`) AS `interactions`, ROUND(try_divide(100.0 * SUM(`contained`),SUM(`interactions`)), 1) AS `containment_rate_pct` FROM `viewo_care`.`observability`.`ai_kpis_daily` WHERE `day` BETWEEN date_sub(current_date(), 29) AND current_date() AND `primary_intent` IS NOT NULL GROUP BY `primary_intent` ORDER BY `interactions` DESC
```
</details>

**Genie's answer:** Over the **last 30 days**, the AI containment rate by intent is shown for **5 intents** in the results. Some of the top values are:
- **wifi_issue**: **68.1%** containment across **4,207** interactions
- **billing_query**: **67.2%** containment across **6,998** interactions
- **billing_dispute**: **67.0%** containment across **1,647** interactions
- **fibre_outage**: **65.8%** containment across **1,084** interactions
- **unknown**: **0.0%** containment across **15** interactions

Across these intents, containment is fairly consistent in the mid-60% range for the main categories, while **unknown** is a clear low-volume outlier.


## Q: How many routers are affected by KI-2026-117 and where?

_status COMPLETED · 19 s · conversation `01f1cde9fd6710f88262e8e83abc4581`_

**Result rows:**

| region | routers_affected |
|---|---|
| Dublin | 16 |
| Leinster | 15 |
| Cork | 11 |
| Galway | 5 |
| Munster/Connacht | 5 |
| Limerick | 3 |

<details><summary>SQL written by Genie</summary>

```sql
SELECT ki117_exposure.region, ki117_exposure.routers_affected
FROM viewo_care.gold.ki117_exposure
WHERE ki117_exposure.region IS NOT NULL AND ki117_exposure.routers_affected IS NOT NULL
ORDER BY ki117_exposure.routers_affected DESC, ki117_exposure.region ASC
```
</details>

**Genie's answer:** There are **55** affected routers across **6** regions in the data shown. Examples include:
- **Dublin:** **16** routers
- **Leinster:** **15** routers
- **Cork:** **11** routers
- **Galway:** **5** routers
- **Munster/Connacht:** **5** routers

**Dublin** has the highest count, while **Limerick** has the lowest at **3**.


## Q: What would the annual contact-centre savings be company-wide if AI contains billing and WiFi contacts at the pilot rate?

_status COMPLETED · 26 s · conversation `01f1cdea090c15978dd1e4e46a5906a3`_

**Result rows:**

| reason | contacts_12m_sample | pilot_containment_pct | annual_contact_cost_eur_sample | annual_savings_eur_sample | annual_savings_eur_company_wide_est |
|---|---|---|---|---|---|
| billing_query | 3165 | 65.1 | 11345.1 | 7388.1 | 1034334.0 |
| wifi_issue | 2480 | 64.6 | 8960.8 | 5792.48 | 810947.0 |
| billing_dispute | 1367 | 64.2 | 7557.12 | 4851.44 | 679202.0 |
| fibre_outage | 1112 | 63.4 | 4048.7 | 2565.92 | 359229.0 |

<details><summary>SQL written by Genie</summary>

```sql
WITH baseline AS (
  SELECT
    `reason`,
    SUM(`contacts`) AS `contacts_12m_sample`,
    SUM(`contact_cost_eur`) AS `contact_cost_12m_sample`
  FROM `viewo_care`.`gold`.`care_baseline_monthly`
  WHERE `reason` IS NOT NULL
    AND `reason` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `reason`
), pilot AS (
  SELECT
    `primary_intent` AS `reason`,
    SUM(`interactions`) AS `pilot_interactions`,
    SUM(`contained`) AS `pilot_contained`,
    try_divide(SUM(`contained`),NULLIF(SUM(`interactions`), 0)) AS `pilot_containment_rate`
  FROM `viewo_care`.`observability`.`ai_kpis_daily`
  WHERE `primary_intent` IS NOT NULL
    AND `source` = 'pilot_synthetic'
    AND `primary_intent` IN ('billing_query', 'billing_dispute', 'wifi_issue', 'fibre_outage')
  GROUP BY `primary_intent`
)
SELECT
  b.`reason`,
  b.`contacts_12m_sample`,
  ROUND(p.`pilot_containment_rate` * 100, 1) AS `pilot_containment_pct`,
  ROUND(b.`contact_cost_12m_sample`, 2) AS `annual_contact_cost_eur_sample`,
  ROUND(b.`contact_cost_12m_sample` * p.`pilot_containment_rate`, 2) AS `annual_savings_eur_sample`,
  ROUND(b.`contact_cost_12m_sample` * p.`pilot_containment_rate` * 140, 0) AS `annual_savings_eur_company_wide_est`
FROM baseline b
INNER JOIN pilot p
  ON b.`reason` = p.`reason`
ORDER BY `annual_savings_eur_sample` DESC
```
</details>

**Genie's answer:** Using the 12-month sample scaled to Viewo Telecom’s full customer base by **140x**, the estimated annual contact-centre savings at current pilot containment rates are **€1,034,334** for **billing_query**, **€679,202** for **billing_dispute**, **€810,947** for **wifi_issue**, and **€359,229** for **fibre_outage**. Combined, these four contact reasons total **€2,883,712** in estimated annual company-wide savings.

Across these four reasons, higher containment rates align with higher savings, with **billing_query** delivering the largest benefit at a **65.1%** pilot containment rate.


## Q: What did the retry storm on the billing model cost us and when?

_status COMPLETED · 18 s · conversation `01f1cdea1890138e865bb0cc44253eaa`_

**Result rows:**

| day | retry_cost_eur | failed_calls | calls | total_retry_cost_eur |
|---|---|---|---|---|
| 2026-10-07 | 9.7588 | 198 | 867 | 30.2883 |
| 2026-10-15 | 1.056 | 20 | 1139 | 30.2883 |
| 2026-10-12 | 1.0115 | 19 | 940 | 30.2883 |
| 2026-10-18 | 0.9123 | 16 | 1178 | 30.2883 |
| 2026-10-20 | 0.8307 | 17 | 1136 | 30.2883 |
| 2026-10-01 | 0.7912 | 15 | 758 | 30.2883 |
| 2026-10-09 | 0.7863 | 12 | 775 | 30.2883 |
| 2026-10-16 | 0.7719 | 15 | 1183 | 30.2883 |
| 2026-10-14 | 0.7716 | 17 | 1007 | 30.2883 |
| 2026-10-13 | 0.6523 | 13 | 992 | 30.2883 |
| 2026-09-25 | 0.651 | 13 | 749 | 30.2883 |
| 2026-10-11 | 0.627 | 12 | 999 | 30.2883 |
| 2026-10-05 | 0.5844 | 11 | 832 | 30.2883 |
| 2026-09-26 | 0.5812 | 10 | 767 | 30.2883 |
| 2026-10-03 | 0.5687 | 11 | 852 | 30.2883 |

<details><summary>SQL written by Genie</summary>

```sql
WITH daily AS (
  SELECT
    `day`,
    SUM(`retry_cost_eur`) AS `retry_cost_eur`,
    SUM(`failed_calls`) AS `failed_calls`,
    SUM(`calls`) AS `calls`
  FROM `viewo_care`.`observability`.`ai_steps_daily`
  WHERE `agent` = 'billing_agent'
    AND `day` IS NOT NULL
    AND `agent` IS NOT NULL
    AND `retry_cost_eur` > 0
  GROUP BY `day`
)
SELECT
  `day`,
  ROUND(`retry_cost_eur`, 4) AS `retry_cost_eur`,
  `failed_calls`,
  `calls`,
  ROUND(SUM(`retry_cost_eur`) OVER (), 4) AS `total_retry_cost_eur`
FROM daily
ORDER BY `retry_cost_eur` DESC, `day` ASC
```
</details>

**Genie's answer:** For the **billing model**, retry costs totaled **EUR 30.2883** across the days shown, with the clear spike happening on **2026-10-07**, when retry cost reached **EUR 9.7588** with **198 failed calls** out of **867 calls**. Examples include:
- **2026-10-07** — **EUR 9.7588**
- **2026-10-15** — **EUR 1.0560**
- **2026-10-12** — **EUR 1.0115**
- **2026-10-18** — **EUR 0.9123**
- **2026-10-20** — **EUR 0.8307**

This points to a **single-day retry storm on 2026-10-07**, with all other daily costs staying at **EUR 1.0560 or below**.

**Genie's answer:** Would you prefer to see retry costs broken down by specific billing model versions or agents instead of just the billing agent overall?


## Q: Which model gives the best quality per euro for invoice reasoning?

_status COMPLETED · 24 s · conversation `01f1cdea234d1542aad27a8c09b486c1`_

**Result rows:**

| use_case | model | quality_score | cost_eur_per_call | quality_per_euro | p50_latency_ms | runs | benchmarked_at |
|---|---|---|---|---|---|---|---|
| billing_invoice_comparison | gpt-oss-120b | 1.0 | 9.8E-4 | 1020.4081632653061 | 5769 | 2 | 2026-10-22T06:56:51.771Z |

<details><summary>SQL written by Genie</summary>

```sql
WITH `candidate_models` AS ( SELECT `use_case`, `model`, `quality_score`, `cost_eur_per_call`, `p50_latency_ms`, `runs`, `benchmarked_at`, try_divide(`quality_score`, `cost_eur_per_call`) AS `quality_per_euro` FROM `viewo_care`.`ai`.`model_benchmark` WHERE `model` IS NOT NULL AND `quality_score` IS NOT NULL AND `cost_eur_per_call` IS NOT NULL AND `cost_eur_per_call` > 0 AND (lower(`use_case`) LIKE '%invoice%' OR lower(`use_case`) LIKE '%billing%') ), `ranked_models` AS ( SELECT `use_case`, `model`, `quality_score`, `cost_eur_per_call`, `quality_per_euro`, `p50_latency_ms`, `runs`, `benchmarked_at`, RANK() OVER (ORDER BY `quality_per_euro` DESC, `quality_score` DESC, `cost_eur_per_call` ASC) AS `rnk` FROM `candidate_models` ) SELECT `use_case`, `model`, `quality_score`, `cost_eur_per_call`, `quality_per_euro`, `p50_latency_ms`, `runs`, `benchmarked_at` FROM `ranked_models` WHERE `rnk` = 1 ORDER BY `quality_per_euro` DESC, `quality_score` DESC, `cost_eur_per_call` ASC
```
</details>

**Genie's answer:** For the invoice-related benchmark, **gpt-oss-120b** gives the best quality per euro for use case **billing_invoice_comparison**, with **quality score 1.0** at **EUR 0.0010 per call** and **quality per euro 1020.4082**, benchmarked on **2026-10-22**. In this result set of **1 row**, **gpt-oss-120b** is also the top-ranked option by definition, with **p50 latency 5769 ms** across **2 runs**.


## Q: What does the AI cost per contained contact versus a human-handled contact, by intent?

_status COMPLETED · 19 s · conversation `01f1cdea3200133aae2155efc9bc1c18`_

**Result rows:**

| primary_intent | interactions | containment_pct | ai_cost_per_contained_eur | human_cost_per_contact_eur | human_to_ai_cost_ratio |
|---|---|---|---|---|---|
| billing_query | 9403 | 65.2 | 0.1481 | 3.35 | 22.6 |
| wifi_issue | 5751 | 64.7 | 0.0496 | 3.34 | 67.4 |
| billing_dispute | 2263 | 64.3 | 0.145 | 3.32 | 22.9 |
| fibre_outage | 1469 | 63.4 | 0.0503 | 3.31 | 65.7 |
| unknown | 15 | 0.0 |  |  | 0.0 |

<details><summary>SQL written by Genie</summary>

```sql
SELECT `primary_intent`, SUM(`interactions`) AS `interactions`, ROUND(try_divide(SUM(`contained`) * 100.0,SUM(`interactions`)), 1) AS `containment_pct`, ROUND(try_divide(SUM(`ai_cost_eur`),NULLIF(SUM(`contained`), 0)), 4) AS `ai_cost_per_contained_eur`, ROUND(try_divide(SUM(`human_cost_avoided_eur`),NULLIF(SUM(`contained`), 0)), 2) AS `human_cost_per_contact_eur`, ROUND(try_divide(SUM(`human_cost_avoided_eur`),NULLIF(SUM(`ai_cost_eur`), 0)), 1) AS `human_to_ai_cost_ratio` FROM `viewo_care`.`observability`.`ai_kpis_daily` WHERE `primary_intent` IS NOT NULL GROUP BY `primary_intent` ORDER BY `interactions` DESC
```
</details>

**Genie's answer:** By intent, the AI cost per contained contact is far below the equivalent human-handled contact cost in all measurable categories shown. Some of the top values are:
- **billing_query**: AI **EUR 0.1481** vs human **EUR 3.35** per contact, with AI about **22.6x** cheaper
- **wifi_issue**: AI **EUR 0.0496** vs human **EUR 3.34** per contact, with AI about **67.4x** cheaper
- **billing_dispute**: AI **EUR 0.1450** vs human **EUR 3.32** per contact, with AI about **22.9x** cheaper
- **fibre_outage**: AI **EUR 0.0503** vs human **EUR 3.31** per contact, with AI about **65.7x** cheaper
- **unknown**: no measurable AI or human cost per contained contact because containment was **0.0%**
Across these 5 intents, AI is cheapest for **wifi_issue** and most expensive for **billing_query**, while human contact cost stays tightly grouped at **EUR 3.31-3.35**.


## Q: Did the quality drift monitor raise any alert in the last 7 days, and what did it trigger?

_status COMPLETED · 13 s · conversation `01f1cdea3db31a37b41042f70a1121ab`_

**Result rows:**

| checked_at | mode | status | signal | scope | current | baseline | delta | action | action_run_id |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-22T06:50:21.365Z | drill | ALERT | judge_pass_rate | claims_backed_by_evidence (drill) | 0.92 | 1.0 | -8.0 | retriggered job 900000000000002 (viewo-care-benchmark) | 900000000000001 |

<details><summary>SQL written by Genie</summary>

```sql
SELECT `checked_at`, `mode`, `status`, `signal`, `scope`, `current`, `baseline`, `delta`, `action`, `action_run_id` FROM `viewo_care`.`observability`.`quality_drift` WHERE `status` = 'ALERT' AND `checked_at` >= current_timestamp() - INTERVAL 7 DAYS ORDER BY `checked_at` DESC
```
</details>

**Genie's answer:** **Yes** — in the last 7 days, the quality drift monitor recorded **1 ALERT** on **2026-10-22 06:50:21 UTC** with **mode = drill**, **status = ALERT**, **signal = judge_pass_rate**, and **scope = claims_backed_by_evidence (drill)**. The alert triggered **action = retriggered job 900000000000002 (viewo-care-benchmark)** with **action_run_id = 900000000000001**; because **mode = drill**, this was a fire drill rather than a real incident.


## Q: How many high churn-risk customers were over-charged by the legacy rating code, and how much do we owe them?

_status COMPLETED · 13 s · conversation `01f1cdea45a71377a133e45b04c71121`_

**Result rows:**

| high_risk_customers | overcharged_high_risk_customers | owed_eur_sample |
|---|---|---|
| 683 | 14 | 37.42 |

<details><summary>SQL written by Genie</summary>

```sql
SELECT COUNT(DISTINCT s.customer_id) AS high_risk_customers,
       COUNT(DISTINCT f.customer_id) AS overcharged_high_risk_customers,
       ROUND(SUM(f.overcharge_eur_inc_vat), 2) AS owed_eur_sample
FROM viewo_care.ai.churn_scores s
LEFT JOIN viewo_care.gold.revenue_assurance_findings f ON f.customer_id = s.customer_id
WHERE s.risk_band = 'high'
```
</details>

**Genie's answer:** In the sample, **14** high churn-risk customers were overcharged by the legacy rating code, and the total amount owed to those customers is **EUR 37.42**. The same result set shows there are **683** high churn-risk customers in total, so the overcharged group is a small subset of the high-risk base.

**Genie's answer:** Would you prefer to see the results only for high churn-risk customers instead of all risk bands?

