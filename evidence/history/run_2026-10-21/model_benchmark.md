# model benchmark · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 9 rows returned by the deployed system** (full output [`raw/model_benchmark.csv`](raw/model_benchmark.csv))

| use_case | model | quality_score | p50_latency_ms | eur_per_call | runs | benchmarked_at |
|---|---|---|---|---|---|---|
| billing_invoice_comparison | claude-haiku-5-5 | 0.925 | 5622 | 0.0078 | 2 | 2026-10-21T18:43:27.057Z |
| billing_invoice_comparison | llama-4-maverick | 1.0 | 7322 | 0.0015 | 2 | 2026-10-21T18:44:46.925Z |
| billing_invoice_comparison | claude-sonnet-5-5 | 0.925 | 7586 | 0.0214 | 2 | 2026-10-21T18:42:53.244Z |
| billing_invoice_comparison | gpt-oss-120b | 0.915 | 11256 | 0.001 | 2 | 2026-10-21T18:44:11.133Z |
| billing_invoice_comparison | claude-opus-5-5 | 0.85 | 14669 | 0.0506 | 2 | 2026-10-21T18:42:13.992Z |
| wifi_troubleshooting | claude-haiku-5-5 | 0.925 | 3262 | 0.0051 | 2 | 2026-10-21T18:45:42.291Z |
| wifi_troubleshooting | gpt-oss-120b | 0.925 | 4415 | 6.0E-4 | 2 | 2026-10-21T18:46:37.738Z |
| wifi_troubleshooting | claude-sonnet-5-5 | 0.85 | 4824 | 0.0159 | 2 | 2026-10-21T18:45:14.818Z |
| wifi_troubleshooting | llama-4-maverick | 1.0 | 5002 | 0.0011 | 2 | 2026-10-21T18:46:07.431Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT use_case, model, quality_score, p50_latency_ms, round(cost_eur_per_call, 4) AS eur_per_call, runs, benchmarked_at
FROM viewo_care.ai.model_benchmark ORDER BY use_case, p50_latency_ms
```
</details>
