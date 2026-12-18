# gateway inference tables · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 6 rows returned by the deployed system** (full output [`raw/gateway_inference_tables.csv`](raw/gateway_inference_tables.csv))

| service | destination_model | calls | ok | p50_ms | last_call |
|---|---|---|---|---|---|
| billing_reasoning_llm | claude-sonnet-5-5 | 32 | 19 | 6127 | 2026-10-21T20:48:13.870Z |
| billing_reasoning_llm | gpt-oss-120b | 2 | 0 | 71 | 2026-10-21T19:55:01.906Z |
| intent_llm | claude-haiku-5-5 | 101 | 101 | 2431 | 2026-10-21T20:50:10.121Z |
| orchestrator_llm | claude-haiku-5-5 | 91 | 91 | 1193 | 2026-10-21T20:48:45.098Z |
| wifi_support_llm | claude-haiku-5-5 | 13 | 13 | 3061 | 2026-10-21T20:48:32.309Z |
| wifi_support_llm | llama-4-maverick | 7 | 2 | 181 | 2026-10-21T20:47:24.108Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT 'intent_llm' AS service, destination_model, count(*) AS calls, count_if(status_code = 200) AS ok,
       percentile_approx(latency_ms, 0.5) AS p50_ms, max(event_time) AS last_call FROM viewo_care.observability.intent_llm_payload GROUP BY ALL
UNION ALL SELECT 'orchestrator_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.orchestrator_llm_payload GROUP BY ALL
UNION ALL SELECT 'billing_reasoning_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.billing_reasoning_llm_payload GROUP BY ALL
UNION ALL SELECT 'wifi_support_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.wifi_support_llm_payload GROUP BY ALL
ORDER BY service, calls DESC
```
</details>
