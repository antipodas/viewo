# Lakebase serving layer and Unity AI Gateway inference tables

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

What the agents read (Lakebase synced tables, row counts and the golden customer as served — DNI and PIN only as hashes) and every model call as logged by the gateway.

## Lakebase synced tables (Postgres): row counts

**Result: 5 rows** (full output [`raw/lakebase_synced_tables.csv`](raw/lakebase_synced_tables.csv))

| synced_table | row_count |
|---|---|
| customer_360 | 9995 |
| billing_invoices | 59970 |
| billing_cdrs | 127476 |
| router_status | 6507 |
| churn_scores | 9995 |

<details><summary>Query that produced this result</summary>

```sql
SELECT 'customer_360' AS synced_table, count(*) AS row_count FROM viewo_care_lakebase.serving.customer_360
UNION ALL SELECT 'billing_invoices', count(*) FROM viewo_care_lakebase.serving.billing_invoices
UNION ALL SELECT 'billing_cdrs', count(*) FROM viewo_care_lakebase.serving.billing_cdrs
UNION ALL SELECT 'router_status', count(*) FROM viewo_care_lakebase.serving.router_status
UNION ALL SELECT 'churn_scores', count(*) FROM viewo_care_lakebase.serving.churn_scores
```
</details>


## The golden customer in Lakebase (no raw PII: DNI and PIN only as hashes) with the model's churn score

**Result: 1 row** (full output [`raw/lakebase_golden_customer.csv`](raw/lakebase_golden_customer.csv))

| customer_id | full_name | plan_name | unlimited_national_calls | national_id_hash | pin_hash | router_serial | churn_risk | risk_band | model_version |
|---|---|---|---|---|---|---|---|---|---|
| CUST-004217 | Alex Byrne | Viewo Unlimited x4 | true | e81ce2850c21… | 83560e45ceef… | VSH6-004217 | 0.0202 | low | 3 |

<details><summary>Query that produced this result</summary>

```sql
SELECT c.customer_id, c.full_name, c.plan_name, c.unlimited_national_calls, left(c.national_id_hash, 12) || '…' AS national_id_hash,
       left(c.pin_hash, 12) || '…' AS pin_hash, c.router_serial, s.churn_risk, s.risk_band, s.model_version
FROM viewo_care_lakebase.serving.customer_360 c LEFT JOIN viewo_care_lakebase.serving.churn_scores s ON s.customer_id = c.customer_id
WHERE c.customer_id = 'CUST-004217'
```
</details>


## The golden router in Lakebase (OSS telemetry the Tech Support agent reads)

**Result: 1 row** (full output [`raw/lakebase_golden_router.csv`](raw/lakebase_golden_router.csv))

| router_serial | customer_id | model | region | eircode | eircode_prefix | firmware_version | last_event_ts | last_event | power_led | fibre_led | wifi_led | wifi_clients | known_issue_id | known_issue_symptom | known_issue_resolution | remote_fix_success_rate | area_incident_id | area_incident_description | events_48h_excerpt |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| VSH6-004217 | CUST-004217 | Viewo Smart Hub 6 | Dublin | D08 XY12 | D08 | 3.4.2 | 2026-10-21T23:00:00.000Z | HEARTBEAT | green | green | off | 0 | KI-2026-117 | WiFi LED off and SSID not broadcast after overnight auto-update to 3.4.2; fibre/internet LED green; wired connection works. | Remote reboot from OSS (action remote_reboot, ~3 min). Patch 3.4.3 rolling out. | 0.92 |  |  | [{"ts":"2026-10-20T06:00:00.000Z","event":"HEARTBEAT","wifi_led":"green","wifi_clients":6,"firmware":"3.4.1"},{"ts":"2026-10-21T06:00:00.000Z","event":"HEARTBEAT","wifi_led":"green","wifi_clients":10,"firmware":"3.4.1"}, |

<details><summary>Query that produced this result</summary>

```sql
SELECT * EXCEPT (events_48h_json), left(events_48h_json, 300) AS events_48h_excerpt
FROM viewo_care_lakebase.serving.router_status WHERE router_serial = 'VSH6-004217'
```
</details>


## Unity AI Gateway inference tables: every model call per service and served model

**Result: 6 rows** (full output [`raw/gateway_inference_tables.csv`](raw/gateway_inference_tables.csv))

| service | destination_model | calls | ok | p50_ms | last_call |
|---|---|---|---|---|---|
| billing_reasoning_llm | claude-sonnet-5-5 | 35 | 22 | 6638 | 2026-10-22T06:47:50.533Z |
| billing_reasoning_llm | gpt-oss-120b | 3 | 0 | 72 | 2026-10-22T06:31:21.143Z |
| intent_llm | claude-haiku-5-5 | 110 | 110 | 2432 | 2026-10-22T06:47:44.366Z |
| orchestrator_llm | claude-haiku-5-5 | 100 | 100 | 1203 | 2026-10-22T06:47:59.910Z |
| wifi_support_llm | claude-haiku-5-5 | 14 | 14 | 3061 | 2026-10-22T06:31:20.214Z |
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


## Non-200 gateway responses by cause (the `thinking` contract — see care/llm.py THINKING_OFF)

**Result: 11 rows** (full output [`raw/gateway_errors_explained.csv`](raw/gateway_errors_explained.csv))

| service | period | destination_model | status_code | cause | calls | first_seen | last_seen |
|---|---|---|---|---|---|---|---|
| billing_reasoning_llm | before the fix | claude-sonnet-5-5 | 200 | ok | 15 | 2026-10-21T18:49:31.626Z | 2026-10-21T19:55:02.025Z |
| billing_reasoning_llm | before the fix | claude-sonnet-5-5 | 400 | thinking=disabled rejected → retried with between_tools | 13 | 2026-10-21T18:49:31.154Z | 2026-10-21T19:52:42.213Z |
| billing_reasoning_llm | before the fix | gpt-oss-120b | 400 | open-weights model rejects the thinking field → retried without it | 2 | 2026-10-21T19:29:08.509Z | 2026-10-21T19:55:01.906Z |
| billing_reasoning_llm | after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC) | claude-sonnet-5-5 | 200 | ok | 7 | 2026-10-21T20:45:20.776Z | 2026-10-22T06:47:50.533Z |
| billing_reasoning_llm | after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC) | gpt-oss-120b | 400 | open-weights model rejects the thinking field → retried without it | 1 | 2026-10-22T06:31:21.143Z | 2026-10-22T06:31:21.143Z |
| wifi_support_llm | before the fix | claude-haiku-5-5 | 200 | ok | 11 | 2026-10-21T18:50:15.862Z | 2026-10-21T19:55:01.812Z |
| wifi_support_llm | before the fix | llama-4-maverick | 200 | ok | 1 | 2026-10-21T19:17:47.726Z | 2026-10-21T19:17:47.726Z |
| wifi_support_llm | before the fix | llama-4-maverick | 400 | open-weights model rejects the thinking field → retried without it | 4 | 2026-10-21T19:16:55.172Z | 2026-10-21T19:55:01.675Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC) | claude-haiku-5-5 | 200 | ok | 3 | 2026-10-21T20:45:22.093Z | 2026-10-22T06:31:20.214Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC) | llama-4-maverick | 200 | ok | 1 | 2026-10-21T20:47:24.108Z | 2026-10-21T20:47:24.108Z |
| wifi_support_llm | after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC) | llama-4-maverick | 400 | open-weights model rejects the thinking field → retried without it | 1 | 2026-10-21T20:47:23.905Z | 2026-10-21T20:47:23.905Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT service, CASE WHEN event_time >= '2026-10-21T20:44:14Z' THEN 'after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC)'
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

