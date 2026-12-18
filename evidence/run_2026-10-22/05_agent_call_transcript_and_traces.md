# One real call to the deployed agents: transcript, every step, traces in Unity Catalog

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

The golden 4-turn call (synthetic customer Alex Byrne) sent to the deployed app https://<your-app-url> session `conv-20261022-071141-dc6b56`. Below: what the customer said, what the agents answered, and every model call, tool call, guardrail decision and action as streamed by the app (161 events, all in [`raw/e2e_golden_call_events.jsonl`](raw/e2e_golden_call_events.jsonl)); then the same turns read back from Unity Catalog as MLflow traces, their spans, and the refund streamed back by Lakehouse Sync.

## Transcript and every step, as streamed by the app

🤖 **Agent:** Hi, thanks for calling Viewo. I'm your virtual assistant and I'm happy to help. What can I do for you today?


### Turn 1

👤 **Customer:** Hi, my last bill is higher than the previous ones and I don't understand why. Oh, and my WiFi hasn't been working since yesterday evening. What's going on?

- `  3.2s` model service `viewo_care.ai.intent_llm` → served by `claude-haiku-5-5` · 3222 ms · 667+181 tokens · €0.001446
- `  3.2s` identity → **id_requested**
- `  4.5s` model service `viewo_care.ai.orchestrator_llm` → served by `claude-haiku-5-5` · 1282 ms · 1099+110 tokens · €0.001517
- `  4.5s` 🤖 **Agent:** I'm sorry about the trouble, and I understand how frustrating it is to see a higher bill and lose your WiFi at the same time. I'd like to look into both for you. Before I can access your account, I need to confirm who I'm speaking with. Could you please tell me your DNI, your national ID number, which is eight digits followed by a letter?
- `  4.5s` **turn end** · 4510 ms · €0.002963 · 2057 tokens · 2 steps

### Turn 2

👤 **Customer:** Of course, my DNI is 7 1 2 3 4 2 1 7 C.

- `  4.7s` model service `viewo_care.ai.intent_llm` → served by `claude-haiku-5-5` · 4737 ms · 821+129 tokens · €0.001349
- `  5.1s` tool `crm_identify_by_national_id` (CRM, agent orchestrator) ok · 348 ms · Lakebase 7.1 ms
- `  5.1s` identity → **pin_requested**
- `  6.1s` model service `viewo_care.ai.orchestrator_llm` → served by `claude-haiku-5-5` · 1056 ms · 1160+45 tokens · €0.001274
- `  6.1s` 🤖 **Agent:** Thank you, Alex. I've found your account. To finish verifying your identity, could you please tell me your 4-digit security PIN?
- `  6.1s` **turn end** · 6149 ms · €0.002653 · 2155 tokens · 4 steps

### Turn 3

👤 **Customer:** Sure, my PIN is 4 8 1 7.

- `  3.9s` model service `viewo_care.ai.intent_llm` → served by `claude-haiku-5-5` · 3941 ms · 900+125 tokens · €0.001403
- `  4.1s` tool `crm_verify_identity` (CRM, agent orchestrator) ok · 162 ms · Lakebase 7.7 ms
- `  4.1s` identity → **verified**
- `  4.3s` tool `crm_get_customer_profile` (CRM, agent orchestrator) ok · 219 ms · Lakebase 79.1 ms
- `  4.3s` 🤖 **Agent:** Thanks Alex, you're verified. Give me a few seconds — I'm checking the charges on your latest bill and the problem with your WiFi at the same time.
- `  7.1s` model service `viewo_care.ai.agent_planner_llm` → served by `claude-haiku-5-5` · 2801 ms · 1357+326 tokens · €0.002748
- `  7.3s` model service `viewo_care.ai.agent_planner_llm` → served by `claude-haiku-5-5` · 2016 ms · 1169+253 tokens · €0.002239
- `  7.7s` tool `bss_get_tariff_plan` (BSS, agent billing_agent) ok · 563 ms · Lakebase 15.6 ms
- `  7.7s` tool `bss_get_call_detail_records` (BSS, agent billing_agent) ok · 576 ms · Lakebase 45.1 ms
- `  7.7s` tool `bss_get_price_changes` (BSS, agent billing_agent) ok · 581 ms · Lakebase 14.3 ms
- `  7.7s` tool `bss_get_invoices` (BSS, agent billing_agent) ok · 588 ms · Lakebase 33.0 ms
- `  7.7s` tool `oss_get_router_status` (OSS, agent tech_support_agent) ok · 426 ms · Lakebase 25.0 ms
- `  7.8s` tool `oss_check_network_incidents` (OSS, agent tech_support_agent) ok · 463 ms · Lakebase 17.6 ms
- `  7.8s` tool `kb_search` (AI Search, agent tech_support_agent) ok · 533 ms
- `  9.4s` model service `viewo_care.ai.agent_planner_llm` → served by `claude-haiku-5-5` · 1694 ms · 4718+5 tokens · €0.004364
- `  9.6s` tool `bss_get_invoice_lines` (BSS, agent billing_agent) ok · 195 ms · Lakebase 15.6 ms
- `  9.6s` tool `bss_get_invoice_lines` (BSS, agent billing_agent) ok · 224 ms · Lakebase 13.9 ms
- `  9.8s` model service `viewo_care.ai.agent_planner_llm` → served by `claude-haiku-5-5` · 1987 ms · 3735+147 tokens · €0.004112
- ` 10.0s` tool `oss_get_known_issues` (OSS, agent tech_support_agent) ok · 158 ms · Lakebase 7.9 ms
- ` 14.4s` model service `viewo_care.ai.wifi_support_llm` → served by `claude-haiku-5-5` · 3592 ms · 2396+615 tokens · €0.005033
- ` 15.4s` model service `viewo_care.ai.orchestrator_llm` → served by `claude-haiku-5-5` · 1059 ms · 1985+124 tokens · €0.002397
- ` 15.4s` 🤖 **Agent:** Thanks for your patience, Alex. A software update overnight stopped your hub's WiFi from starting, but your internet line itself is working fine. I can restart your hub remotely, which takes about three minutes and fixes this in most cases, and a permanent fix is being rolled out automatically. Would you like me to restart your hub now? Once you've answered, we'll go through your bill.
- ` 22.7s` model service `viewo_care.ai.billing_reasoning_llm` → served by `claude-sonnet-5-5` · 13069 ms · 2898+2054 tokens · €0.036344
- ` 22.7s` **guardrail** {"layer": "Agent · claims policy", "decision": "ALLOW", "detail": {"amount_eur": 0.55, "evidence": true, "auto_limit_eur": 50.0, "requires_human_approval": false}}
- ` 22.9s` tool `bss_create_billing_claim` (BSS, agent billing_agent) ok · 206 ms
- ` 22.9s` **action** {"action": "bss_create_billing_claim", "claims": [{"claim_id": "CLM-5831A0CC", "status": "approved_auto_refund", "amount_eur": 0.55, "refund_channel": "credit on next bill", "already_registered": false}]}
- ` 22.9s` **guardrail** {"layer": "Agent · retention policy (churn model)", "decision": "NO_ACTION", "detail": {"churn_risk": 0.0202, "band": "low", "model_version": "3", "drivers": ["line_count"], "service_failure": true}}
- ` 22.9s` **turn end** · 22920 ms · €0.05912 · 22807 tokens · 24 steps

### Turn 4

👤 **Customer:** Yes please, go ahead and reboot it.

- `  2.2s` model service `viewo_care.ai.intent_llm` → served by `claude-haiku-5-5` · 2179 ms · 1032+113 tokens · €0.001469
- `  2.2s` **guardrail** {"layer": "Agent · explicit consent", "decision": "ALLOW", "detail": {"action": "remote_reboot", "consent": true}}
- `  2.6s` tool `oss_remote_reboot_router` (OSS, agent tech_support_agent) ok · 376 ms
- `  2.8s` tool `oss_get_router_status` (OSS, agent tech_support_agent) ok · 268 ms · Lakebase 14.9 ms
- `  3.0s` tool `oss_open_tech_ticket` (OSS, agent tech_support_agent) ok · 171 ms
- `  3.0s` **action** {"action": "oss_remote_reboot_router", "result": {"action_id": "ACT-9006BA32", "router_serial": "VSH6-004217", "action": "remote_reboot", "status": "completed", "duration_s": 174}}
- `  5.1s` model service `viewo_care.ai.orchestrator_llm` → served by `claude-haiku-5-5` · 2140 ms · 2282+214 tokens · €0.003084
- `  5.1s` 🤖 **Agent:** Good news, Alex: the reboot is complete, your WiFi is back on, and your devices are reconnecting now. The support ticket has been closed as resolved.

Now, about your bill. Your September invoice is one hundred and seven euro fifty-two, which is two euro fifty-three more than August. Most of that comes from two price rises we notified you of in July, one on your fibre and one on your TV, each ninety-nine cents. The other fifty-five cents was a national call that your unlimited plan should have covered, and that was our mistake. We've approved a refund for it, and the credit will appear on your next bill. Your reference ends in A, zero, C, C.
- `  5.1s` **turn end** · 5144 ms · €0.004643 · 3641 tokens · 6 steps

**Call total: 4 turns · €0.0694 of AI.**


## Those turns as MLflow traces stored in Unity Catalog

**Result: 4 rows** (full output [`raw/e2e_traces_in_uc.csv`](raw/e2e_traces_in_uc.csv))

| trace_id | request_time | state | duration_ms | spans | customer_said | agent_replied |
|---|---|---|---|---|---|---|
| 7b3d63d72802c4523d70ea1712d4c3d5 | 2026-10-22T07:11:42.009Z | OK | 4511.0 | 3 | Hi, my last bill is higher than the previous ones and I don't understand why. Oh, and my W | I'm sorry about the trouble, and I understand how frustrating it is to see a higher bill and lose your WiFi at the same time. I'd like to look into both for you |
| b7dda5107037be39acbe00b4a3dea172 | 2026-10-22T07:11:46.584Z | OK | 6149.0 | 4 | Of course, my DNI is 7 1 2 3 4 2 1 7 C. | Thank you, Alex. I've found your account. To finish verifying your identity, could you please tell me your 4-digit security PIN? |
| 8005c5d75cc0d02a229ac1fa7c7900bd | 2026-10-22T07:11:52.783Z | OK | 22920.0 | 20 | Sure, my PIN is 4 8 1 7. | Thanks for your patience, Alex. A software update overnight stopped your hub's WiFi from starting, but your internet line itself is working fine. I can restart |
| f3dabf6943fa7d00ff21a13dcdd4bcd1 | 2026-10-22T07:12:15.776Z | OK | 5144.0 | 7 | Yes please, go ahead and reboot it. | Good news, Alex: the reboot is complete, your WiFi is back on, and your devices are reconnecting now. The support ticket has been closed as resolved.  Now, abo |

<details><summary>Query that produced this result</summary>

```sql
SELECT trace_id, request_time, state, round(execution_duration_ms) AS duration_ms, size(spans) AS spans,
       left(get_json_object(request, '$.user_text'), 90) AS customer_said, left(response, 160) AS agent_replied
FROM viewo_care.observability.viewo_traces_trace_unified WHERE trace_id IN ('7b3d63d72802c4523d70ea1712d4c3d5', 'b7dda5107037be39acbe00b4a3dea172', '8005c5d75cc0d02a229ac1fa7c7900bd', 'f3dabf6943fa7d00ff21a13dcdd4bcd1') ORDER BY request_time
```
</details>


## Span breakdown of the PIN turn (both specialists in parallel)

**Result: 20 rows** (full output [`raw/e2e_trace_spans.csv`](raw/e2e_trace_spans.csv))

| span | ms | status |
|---|---|---|
| orchestrator.turn | 22919.0 | STATUS_CODE_OK |
| orchestrator.detect_intent_sentiment | 3941.0 | STATUS_CODE_OK |
| orchestrator.tool.crm_verify_identity | 163.0 | STATUS_CODE_OK |
| orchestrator.tool.crm_get_customer_profile | 219.0 | STATUS_CODE_OK |
| orchestrator.agent_registry.discover | 0.0 | STATUS_CODE_OK |
| billing_agent | 18589.0 | STATUS_CODE_OK |
| tech_support_agent | 10028.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoices | 588.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_get_router_status | 426.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_check_network_incidents | 463.0 | STATUS_CODE_OK |
| tech_support_agent.tool.kb_search | 533.0 | STATUS_CODE_OK |
| billing_agent.plan_tools#2 | 1695.0 | STATUS_CODE_OK |
| tech_support_agent.plan_tools#2 | 1987.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoice_lines | 195.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoice_lines | 225.0 | STATUS_CODE_OK |
| billing_agent.compare_invoices_detect_wrong_charges | 13070.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_get_known_issues | 158.0 | STATUS_CODE_OK |
| tech_support_agent.diagnose_with_rag | 3592.0 | STATUS_CODE_OK |
| orchestrator.compose_partial_reply | 1060.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_create_billing_claim | 207.0 | STATUS_CODE_OK |

<details><summary>Query that produced this result</summary>

```sql
SELECT s.name AS span, round((s.end_time_unix_nano - s.start_time_unix_nano) / 1e6) AS ms, s.status.code AS status
FROM viewo_care.observability.viewo_traces_trace_unified t LATERAL VIEW explode(t.spans) x AS s
WHERE t.trace_id = '8005c5d75cc0d02a229ac1fa7c7900bd' ORDER BY s.start_time_unix_nano
```
</details>


## The refund claim written to Lakebase, as change rows streamed back to UC by Lakehouse Sync

**Result: 1 row** (full output [`raw/e2e_lakehouse_sync.csv`](raw/e2e_lakehouse_sync.csv))

| claim_id | customer_id | invoice_id | amount_eur | status | created_by_agent | _pg_change_type | _timestamp |
|---|---|---|---|---|---|---|---|
| CLM-5831A0CC | CUST-004217 | INV-202609-004217 | 0.55 | approved_auto_refund | billing_agent | insert | 2026-10-22T07:12:15.670 |

<details><summary>Query that produced this result</summary>

```sql
SELECT claim_id, customer_id, invoice_id, amount_eur, status, created_by_agent, _pg_change_type, _timestamp
FROM viewo_care.ops.lb_billing_claims_history WHERE claim_id IN ('CLM-5831A0CC') ORDER BY _timestamp
```
</details>

