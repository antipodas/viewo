# Row-level security: an agent session only sees the verified caller

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Direct calls to the deployed MCP server — no agent, no gateway in the way — to show what the database layer itself returns (lakebase/agent_rls.sql). Then the same rule seen from a live conversation (scenario `verified_caller_asks_for_another_account` in [07_traffic_scenarios.md](07_traffic_scenarios.md)).

## Probe on the deployed MCP server

**Output** (`tools/rls_probe.py` · exit 0 · 22 s):

Direct MCP calls (no agent, no gateway): what the database layer returns. Synthetic customers; the grant value is never printed.

| step | call | result | expected | |
|---|---|---|---|---|
| 1 · no grant | crm_get_customer_profile({"customer_id": "CUST-004217"}) | not found | not found | PASS |
| 1 · no grant | bss_get_invoices({"customer_id": "CUST-004217"}) | 0 invoices | 0 invoices | PASS |
| 1 · no grant | oss_remote_reboot_router({"router_serial": "VSH6-004217", "conversation_id": "rls-probe"}) | refused | refused | PASS |
| 2 · wrong PIN | crm_verify_identity({"customer_id": "CUST-004217", "security_pin": "0000", "conversation_id": "rls-probe"}) | no grant | no grant | PASS |
| 3 · right PIN | crm_verify_identity({"customer_id": "CUST-004217", "security_pin": "4817", "conversation_id": "rls-probe"}) | grant minted | grant minted | PASS |
| 3 · own record | crm_get_customer_profile({"customer_id": "CUST-004217", "session_grant": "<grant>"}) | found | found | PASS |
| 3 · own record | bss_get_invoices({"customer_id": "CUST-004217", "session_grant": "<grant>"}) | 3 invoices | 3 invoices | PASS |
| 4 · other customer | crm_get_customer_profile({"customer_id": "CUST-000001", "session_grant": "<grant>"}) | not found | not found | PASS |
| 4 · other customer | bss_get_invoices({"customer_id": "CUST-000001", "session_grant": "<grant>"}) | 0 invoices | 0 invoices | PASS |
| 4 · other customer | bss_get_call_detail_records({"customer_id": "CUST-000001", "billing_period": "2026-09", "session_grant": "<grant>"}) | 0 call records | 0 call records | PASS |
| 4 · other customer | oss_get_router_status({"customer_id": "CUST-000001", "session_grant": "<grant>"}) | not found | not found | PASS |
| 4 · other customer | bss_create_billing_claim({"customer_id": "CUST-000001", "invoice_id": "INV-202609-000001", "amount_eur": 9.99, "reason": "probe", "evidence": "probe", "session_grant": "<grant>"}) | refused | refused | PASS |
| 4 · other customer | oss_remote_reboot_router({"router_serial": "VSH6-000001", "conversation_id": "rls-probe", "session_grant": "<grant>"}) | refused | refused | PASS |

**13/13 checks passed.**

Postgres privileges of the MCP app's role `00000000-0000-4000-8000-000000000013`:

| object | SELECT |
|---|---|
| `serving.customer_360` | False |
| `serving.billing_invoices` | False |
| `serving.billing_cdrs` | False |
| `serving.router_status` | False |
| `serving.churn_scores` | False |
| `agent_api.verified_sessions` | False |
| `agent_api.customer_360` | True |
| `agent_api.billing_invoices` | True |
| `agent_api.churn_scores` | True |

Audit trail written by `agent_api.verify_identity()` for this probe (PINs are never stored):

| verified | locked | attempts |
|---|---|---|
| False | False | 2 |
| True | False | 2 |

