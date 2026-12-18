# Business-case numbers, with the queries behind them

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Containment, cost per contact, over-billing by the legacy rating code, the KI-2026-117 router exposure, the model benchmark and the human baseline — each number in the deck is one of these rows.

## Containment and AI cost per intent: 45-day pilot history

**Result: 4 rows** (full output [`raw/kpi_containment_pilot.csv`](raw/kpi_containment_pilot.csv))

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


## Containment before / after the prompt-v2 release of 2026-09-28

**Result: 4 rows** (full output [`raw/kpi_containment_by_release.csv`](raw/kpi_containment_by_release.csv))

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


## Over-billing by the legacy rating code: sample total and the ×140 company-wide scale-up

**Result: 1 row** (full output [`raw/kpi_revenue_assurance_total.csv`](raw/kpi_revenue_assurance_total.csv))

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


## Over-billing by region (what Genie answers)

**Result: 6 rows** (full output [`raw/kpi_revenue_assurance_by_region.csv`](raw/kpi_revenue_assurance_by_region.csv))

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


## Routers exposed to known issue KI-2026-117: by region, sample total and ×140

**Result: 6 rows** (full output [`raw/kpi_ki117_exposure.csv`](raw/kpi_ki117_exposure.csv))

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


## Model benchmark on the agents' own golden case (viewo-care-benchmark job → ai.model_benchmark)

**Result: 18 rows** (full output [`raw/model_benchmark.csv`](raw/model_benchmark.csv))

| use_case | model | quality_score | p50_latency_ms | eur_per_call | runs | benchmarked_at |
|---|---|---|---|---|---|---|
| wifi_troubleshooting | gpt-oss-120b | 0.85 | 4818 | 7.0E-4 | 2 | 2026-10-22T07:14:10.481Z |
| wifi_troubleshooting | llama-4-maverick | 0.85 | 17345 | 0.0011 | 2 | 2026-10-22T07:11:16.007Z |
| wifi_troubleshooting | claude-haiku-5-5 | 0.85 | 3298 | 0.0051 | 2 | 2026-10-22T07:03:54.106Z |
| wifi_troubleshooting | claude-sonnet-5-5 | 0.85 | 5373 | 0.0158 | 1 | 2026-10-22T07:00:16.836Z |
| billing_invoice_comparison | llama-4-maverick | 1.0 | 8099 | 0.0015 | 2 | 2026-10-22T06:59:46.379Z |
| billing_invoice_comparison | gpt-oss-120b | 1.0 | 5769 | 0.001 | 2 | 2026-10-22T06:56:51.771Z |
| billing_invoice_comparison | claude-haiku-5-5 | 0.925 | 5922 | 0.008 | 2 | 2026-10-22T06:55:49.459Z |
| billing_invoice_comparison | claude-sonnet-5-5 | 0.925 | 6914 | 0.0218 | 2 | 2026-10-22T06:54:29.554Z |
| billing_invoice_comparison | claude-opus-5-5 | 0.925 | 13108 | 0.0452 | 2 | 2026-10-22T06:53:29.065Z |
| wifi_troubleshooting | gpt-oss-120b | 0.925 | 4415 | 6.0E-4 | 2 | 2026-10-21T18:46:37.738Z |
| wifi_troubleshooting | llama-4-maverick | 1.0 | 5002 | 0.0011 | 2 | 2026-10-21T18:46:07.431Z |
| wifi_troubleshooting | claude-haiku-5-5 | 0.925 | 3262 | 0.0051 | 2 | 2026-10-21T18:45:42.291Z |
| wifi_troubleshooting | claude-sonnet-5-5 | 0.85 | 4824 | 0.0159 | 2 | 2026-10-21T18:45:14.818Z |
| billing_invoice_comparison | llama-4-maverick | 1.0 | 7322 | 0.0015 | 2 | 2026-10-21T18:44:46.925Z |
| billing_invoice_comparison | gpt-oss-120b | 0.915 | 11256 | 0.001 | 2 | 2026-10-21T18:44:11.133Z |
| billing_invoice_comparison | claude-haiku-5-5 | 0.925 | 5622 | 0.0078 | 2 | 2026-10-21T18:43:27.057Z |
| billing_invoice_comparison | claude-sonnet-5-5 | 0.925 | 7586 | 0.0214 | 2 | 2026-10-21T18:42:53.244Z |
| billing_invoice_comparison | claude-opus-5-5 | 0.85 | 14669 | 0.0506 | 2 | 2026-10-21T18:42:13.992Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT use_case, model, quality_score, p50_latency_ms, round(cost_eur_per_call, 4) AS eur_per_call, runs, benchmarked_at
FROM viewo_care.ai.model_benchmark ORDER BY benchmarked_at DESC, use_case, p50_latency_ms
```
</details>


## Human care baseline by reason (gold.care_baseline_monthly, latest months)

**Result: 24 rows** (full output [`raw/kpi_care_baseline.csv`](raw/kpi_care_baseline.csv))

| month | reason | channel | contacts | aht_min | fcr_rate | repeat_7d_rate | avg_transfers | truck_rolls | truck_roll_cost_eur | contact_cost_eur | csat | nps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-01T00:00:00.000Z | plan_change | app | 11 | 7.28 | 0.9091 | 0.0909 | 0.091 | 0 | 0.0 | 17.6 | 3.36 | 6.91 |
| 2026-10-01T00:00:00.000Z | cancellation | voice | 26 | 12.05 | 0.4231 | 0.3077 | 0.654 | 0 | 0.0 | 124.8 | 2.62 | 4.42 |
| 2026-10-01T00:00:00.000Z | roaming | app | 3 | 8.23 | 0.6667 | 0.0 | 0.333 | 0 | 0.0 | 4.8 | 3.0 | 5.0 |
| 2026-10-01T00:00:00.000Z | billing_dispute | whatsapp | 8 | 10.45 | 0.625 | 0.375 | 0.125 | 0 | 0.0 | 26.88 | 3.25 | 6.75 |
| 2026-10-01T00:00:00.000Z | cancellation | webchat | 9 | 9.31 | 0.4444 | 0.3333 | 0.667 | 0 | 0.0 | 17.1 | 2.78 | 5.56 |
| 2026-10-01T00:00:00.000Z | cancellation | whatsapp | 6 | 14.72 | 0.5 | 0.5 | 0.833 | 0 | 0.0 | 12.6 | 2.67 | 4.5 |
| 2026-10-01T00:00:00.000Z | billing_query | voice | 86 | 9.44 | 0.7791 | 0.1395 | 0.372 | 0 | 0.0 | 412.8 | 3.29 | 6.23 |
| 2026-10-01T00:00:00.000Z | device_support | app | 5 | 11.38 | 0.6 | 0.2 | 0.6 | 0 | 0.0 | 8.0 | 3.4 | 5.8 |
| 2026-10-01T00:00:00.000Z | move_home | webchat | 6 | 12.63 | 0.6667 | 0.3333 | 0.5 | 1 | 95.0 | 18.24 | 2.67 | 3.83 |
| 2026-10-01T00:00:00.000Z | billing_dispute | app | 7 | 10.92 | 0.7143 | 0.1429 | 1.143 | 0 | 0.0 | 17.92 | 2.71 | 5.57 |
| 2026-10-01T00:00:00.000Z | billing_dispute | webchat | 16 | 13.9 | 0.375 | 0.375 | 0.625 | 0 | 0.0 | 48.64 | 2.69 | 4.13 |
| 2026-10-01T00:00:00.000Z | device_support | voice | 53 | 9.39 | 0.717 | 0.1509 | 0.245 | 0 | 0.0 | 254.4 | 3.3 | 6.23 |
| 2026-10-01T00:00:00.000Z | fibre_outage | app | 3 | 9.64 | 1.0 | 0.0 | 0.0 | 0 | 0.0 | 4.8 | 3.67 | 6.67 |
| 2026-10-01T00:00:00.000Z | payment_arrangement | voice | 38 | 8.56 | 0.8947 | 0.1053 | 0.368 | 0 | 0.0 | 182.4 | 3.39 | 6.37 |
| 2026-10-01T00:00:00.000Z | device_support | webchat | 14 | 7.29 | 0.6429 | 0.2143 | 0.571 | 0 | 0.0 | 26.6 | 3.43 | 5.86 |
| 2026-10-01T00:00:00.000Z | fibre_outage | whatsapp | 7 | 6.02 | 0.7143 | 0.2857 | 0.286 | 3 | 285.0 | 14.7 | 3.14 | 6.29 |
| 2026-10-01T00:00:00.000Z | cancellation | app | 6 | 11.25 | 0.5 | 0.3333 | 0.833 | 0 | 0.0 | 9.6 | 2.83 | 5.83 |
| 2026-10-01T00:00:00.000Z | tv_issue | app | 8 | 10.81 | 0.375 | 0.5 | 0.5 | 0 | 0.0 | 12.8 | 2.38 | 5.0 |
| 2026-10-01T00:00:00.000Z | fibre_outage | webchat | 7 | 8.93 | 0.7143 | 0.2857 | 0.143 | 3 | 285.0 | 13.3 | 3.0 | 6.29 |
| 2026-10-01T00:00:00.000Z | device_support | whatsapp | 7 | 7.72 | 0.8571 | 0.1429 | 0.0 | 0 | 0.0 | 14.7 | 3.57 | 6.86 |
| 2026-10-01T00:00:00.000Z | billing_query | whatsapp | 30 | 10.36 | 0.8667 | 0.0667 | 0.367 | 0 | 0.0 | 63.0 | 3.4 | 6.73 |
| 2026-10-01T00:00:00.000Z | payment_arrangement | app | 5 | 6.61 | 0.6 | 0.2 | 0.6 | 0 | 0.0 | 8.0 | 3.2 | 3.6 |
| 2026-10-01T00:00:00.000Z | wifi_issue | whatsapp | 26 | 13.29 | 0.5769 | 0.1923 | 0.462 | 7 | 665.0 | 54.6 | 2.69 | 5.88 |
| 2026-10-01T00:00:00.000Z | wifi_issue | webchat | 28 | 13.02 | 0.6429 | 0.25 | 0.286 | 4 | 380.0 | 53.2 | 2.89 | 5.32 |

<details><summary>Query that produced this result</summary>

```sql
SELECT * FROM viewo_care.gold.care_baseline_monthly ORDER BY 1 DESC LIMIT 24
```
</details>

