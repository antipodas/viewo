# e2e trace spans · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 25 rows returned by the deployed system** (full output [`raw/e2e_trace_spans.csv`](raw/e2e_trace_spans.csv))

| span | ms | status |
|---|---|---|
| orchestrator.turn | 15723.0 | STATUS_CODE_OK |
| orchestrator.detect_intent_sentiment | 2331.0 | STATUS_CODE_OK |
| orchestrator.tool.crm_verify_identity | 134.0 | STATUS_CODE_OK |
| orchestrator.tool.crm_get_customer_profile | 221.0 | STATUS_CODE_OK |
| orchestrator.agent_registry.discover | 0.0 | STATUS_CODE_OK |
| billing_agent | 13029.0 | STATUS_CODE_OK |
| billing_agent.plan_tools#1 | 2333.0 | STATUS_CODE_OK |
| tech_support_agent | 9170.0 | STATUS_CODE_OK |
| tech_support_agent.plan_tools#1 | 1350.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_get_router_status | 253.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_check_network_incidents | 166.0 | STATUS_CODE_OK |
| tech_support_agent.tool.kb_search | 380.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoices | 214.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_tariff_plan | 913.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_price_changes | 276.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_call_detail_records | 279.0 | STATUS_CODE_OK |
| tech_support_agent.plan_tools#2 | 2772.0 | STATUS_CODE_OK |
| billing_agent.plan_tools#2 | 770.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoice_lines | 190.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_get_invoice_lines | 179.0 | STATUS_CODE_OK |
| billing_agent.compare_invoices_detect_wrong_charges | 7158.0 | STATUS_CODE_OK |
| tech_support_agent.tool.oss_get_known_issues | 219.0 | STATUS_CODE_OK |
| tech_support_agent.diagnose_with_rag | 3018.0 | STATUS_CODE_OK |
| orchestrator.compose_partial_reply | 1155.0 | STATUS_CODE_OK |
| billing_agent.tool.bss_create_billing_claim | 216.0 | STATUS_CODE_OK |

<details><summary>Query that produced this result</summary>

```sql
SELECT s.name AS span, round((s.end_time_unix_nano - s.start_time_unix_nano) / 1e6) AS ms, s.status.code AS status
FROM viewo_care.observability.viewo_traces_trace_unified t LATERAL VIEW explode(t.spans) x AS s
WHERE t.trace_id = 'eeeb18c268deb5c3f2baf9c4c8f83178' ORDER BY s.start_time_unix_nano
```
</details>
