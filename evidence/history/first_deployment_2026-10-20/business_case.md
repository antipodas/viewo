> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Business case · computed from the platform's own data (2026-10-20)

All inputs below were queried from the gold / observability tables produced by the Lakeflow pipeline
(`tools/q.sh "<sql>"`, outputs pasted verbatim). The dataset is a **10,000-customer synthetic sample**; Viewo Telecom
(fictional) has **~1.4 M customers**, so company-wide figures use a **×140** scale factor. Every assumption is listed.

## 1. Human baseline — 12 months of contact-centre history (`gold.care_baseline_monthly`)

```
grp,contacts,contact_cost,truck_rolls,truck_cost,fcr,repeat7,aht
billing,4532,18902.0,0,0.0,0.687,0.176,11.2
other,10876,40608.0,374,35530.0,0.736,0.145,9.3
tech,3592,13010.0,644,61180.0,0.606,0.217,11.8
total_care_cost,total_contacts
169230.0,19000
```

Billing + broadband/WiFi = **8,124 of 19,000 contacts (43 %)** and **€93,092 of €169,230 (55 %) of cost to serve** once
engineer visits (truck rolls, €95 each) are included. Human FCR is 68.7 % (billing) and 60.6 % (tech); 17.6–21.7 % of
those customers call again within 7 days; AHT ≈ 11–12 minutes.

## 2. AI pilot — 45 days, after the prompt v2 release (`observability.ai_kpis_daily`, source = pilot)

```
grp,n,containment,ai_cost_per,truck_avoid_rate
tech,4516,0.696,0.0322,0.0782
billing,7357,0.682,0.0962,0.0183
```

The live golden call measured end-to-end on the deployed app: **€0.069 of AI cost for the whole 3-turn conversation** (€0.052 with both gateway service policies attached,
`evidence/e2e_conversation_with_policies.md`),
first spoken response in < 4 s, both issues resolved in ~40 s of system time (see `evidence/e2e_conversation.md`).

## 3. Revenue assurance and known-issue exposure

```
customers,calls,owed_month                       (gold.revenue_assurance_findings, latest billed month)
177,771,408.4
sum(routers_affected)                            (gold.ki117_exposure)
55
```

## 4. Annualised value, company-wide (×140)

| Lever | Calculation | Base case | Conservative (50 % of pilot rates) |
|---|---|---|---|
| Billing contacts contained | 634,480 contacts × 68.2 % × €4.17 avg cost − €0.096 AI cost × 634,480 | **€1.74 M** | €0.87 M |
| Broadband/WiFi contacts contained | 502,880 × 69.6 % × €3.62 − €0.032 × 502,880 | **€1.25 M** | €0.62 M |
| Engineer visits avoided (remote diagnosis + reboot) | 502,880 × 7.8 % × €95 | **€3.73 M** | €1.86 M |
| **Total net operating benefit** | | **≈ €6.7 M / year** | **≈ €3.4 M / year** |
| Over-billing found at source (legacy rating code) | €408.4 / month × 140 × 12 | €0.69 M / year refunded proactively instead of via complaints; fix the rating rule | — |
| Proactive fix for KI-2026-117 | 55 × 140 = 7,700 hubs down today → remote reboot campaign | ≈ 7,700 calls + ~1,380 engineer visits avoided (≈ €0.16 M) per incident | — |

**Assumptions**: human cost per contact = channel-weighted average from the baseline table (voice €4.80, webchat €1.90,
WhatsApp €2.10, app €1.60; disputes and moves ×1.6); truck roll €95; AI cost from token usage × list price per model
(`ai.model_prices`); all billing/WiFi contacts are first offered to the AI agents; the pilot is synthetic and must be
replaced by a real pilot measurement. Platform run cost (Databricks Apps, Lakebase, AI Search, SQL warehouse, pipeline)
is **not** netted above and should be sized with the account team (order of magnitude: low hundreds of k€/year at this scale,
i.e. payback in months even in the conservative case).

## 5. KPIs the buyer tracks (and where they are measured)

| KPI | Baseline (human) | With agents | Where |
|---|---|---|---|
| Cost to serve per billing/WiFi contact | €3.62–€4.17 | €0.03–€0.10 AI cost when contained | Dashboard · AI cost |
| First-contact resolution | 60.6–68.7 % | 68–70 % contained + warm hand-off with full context | Dashboard · Business |
| Time to first answer / AHT | 11–12 min AHT | < 4 s first answer, ~30 s full diagnosis | Traces (MLflow) |
| Engineer visits | 17.9 % of WiFi/fibre contacts | 7.8 % of AI tech contacts avoid one | Dashboard · Business |
| Over-billing exposure | unknown | €408 / month in the sample, by region | Genie · Revenue assurance |
