# gateway errors explained · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 10 rows returned by the deployed system** (full output [`raw/gateway_errors_explained.csv`](raw/gateway_errors_explained.csv))

| service | period | destination_model | status_code | cause | calls | first_seen | last_seen |
|---|---|---|---|---|---|---|---|
| billing_reasoning_llm | before the fix | claude-sonnet-5-5 | 200 | ok | 15 | 2026-10-21T18:49:31.626Z | 2026-10-21T19:55:02.025Z |
| billing_reasoning_llm | before the fix | claude-sonnet-5-5 | 400 | thinking=disabled rejected → retried with between_tools | 13 | 2026-10-21T18:49:31.154Z | 2026-10-21T19:52:42.213Z |
| billing_reasoning_llm | before the fix | gpt-oss-120b | 400 | open-weights model rejects the thinking field → retried without it | 2 | 2026-10-21T19:29:08.509Z | 2026-10-21T19:55:01.906Z |
| billing_reasoning_llm | after the THINKING_OFF fix (deployed 20:44 UTC) | claude-sonnet-5-5 | 200 | ok | 4 | 2026-10-21T20:45:20.776Z | 2026-10-21T20:48:13.870Z |
| wifi_support_llm | before the fix | claude-haiku-5-5 | 200 | ok | 11 | 2026-10-21T18:50:15.862Z | 2026-10-21T19:55:01.812Z |
| wifi_support_llm | before the fix | llama-4-maverick | 200 | ok | 1 | 2026-10-21T19:17:47.726Z | 2026-10-21T19:17:47.726Z |
| wifi_support_llm | before the fix | llama-4-maverick | 400 | open-weights model rejects the thinking field → retried without it | 4 | 2026-10-21T19:16:55.172Z | 2026-10-21T19:55:01.675Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 20:44 UTC) | claude-haiku-5-5 | 200 | ok | 2 | 2026-10-21T20:45:22.093Z | 2026-10-21T20:48:32.309Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 20:44 UTC) | llama-4-maverick | 200 | ok | 1 | 2026-10-21T20:47:24.108Z | 2026-10-21T20:47:24.108Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 20:44 UTC) | llama-4-maverick | 400 | open-weights model rejects the thinking field → retried without it | 1 | 2026-10-21T20:47:23.905Z | 2026-10-21T20:47:23.905Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT service, CASE WHEN event_time >= '2026-10-21T20:44:14Z' THEN 'after the THINKING_OFF fix (deployed 20:44 UTC)'
                    ELSE 'before the fix' END AS period, destination_model, status_code,
       CASE WHEN response LIKE '%between_tools%' THEN 'thinking=disabled rejected → retried with between_tools'
            WHEN response LIKE '%unknown field%thinking%' THEN 'open-weights model rejects the thinking field → retried without it'
            WHEN status_code = 200 THEN 'ok' ELSE left(response, 80) END AS cause, count(*) AS calls,
       min(event_time) AS first_seen, max(event_time) AS last_seen
FROM (SELECT 'billing_reasoning_llm' AS service, * FROM viewo_care.observability.billing_reasoning_llm_payload
      UNION ALL SELECT 'wifi_support_llm', * FROM viewo_care.observability.wifi_support_llm_payload)
GROUP BY ALL ORDER BY service, period DESC, destination_model, status_code
```
</details>
