"""Row-level security probe against the DEPLOYED MCP server (viewo-bss-oss-mcp), bypassing the agents and the gateway on purpose:
what does the database layer itself return when the caller is not the verified customer?

  1. no session grant                     → reads return nothing, writes are refused
  2. wrong PIN                            → no grant is minted
  3. Alex's correct PIN → grant          → Alex's own rows
  4. Alex's grant + another customer_id  → nothing (reads) / refused (writes)
  5. the MCP role's own privileges        → no SELECT on serving.*, only the agent_api views (Postgres catalog)

Synthetic data only. Usage: DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python tools/rls_probe.py
"""
import json
import os
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks_mcp import DatabricksMCPClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "bss_oss_mcp"))
import lakebase  # noqa: E402

w = WorkspaceClient(profile=os.environ["DATABRICKS_CONFIG_PROFILE"])
app = w.apps.get("viewo-bss-oss-mcp")
mcp = DatabricksMCPClient(server_url=f"{app.url}/mcp", workspace_client=w)
OWN, OTHER = "CUST-004217", "CUST-000001"
rows = []


def call(name: str, args: dict) -> dict:
    res = mcp.call_tool(name, args)
    return json.loads("".join(getattr(c, "text", "") for c in (res.content or [])) or "{}")


def check(step: str, tool: str, args: dict, summarize, expect: str):
    out = call(tool, args)
    got = summarize(out)
    shown = {k: ("<grant>" if k == "session_grant" else v) for k, v in args.items()}
    rows.append((step, f"{tool}({json.dumps(shown)})", got, expect, "PASS" if got == expect else "FAIL"))
    return out


n_inv = lambda o: f"{len(o.get('invoices', []))} invoices"  # noqa: E731
n_cdr = lambda o: f"{len(o.get('cdrs', []))} call records"  # noqa: E731
found = lambda o: "found" if o.get("found") else "not found"  # noqa: E731
refused = lambda o: "refused" if o.get("refused") else f"executed {o.get('action_id') or o.get('claim_id') or o.get('ticket_id')}"  # noqa: E731

check("1 · no grant", "crm_get_customer_profile", {"customer_id": OWN}, found, "not found")
check("1 · no grant", "bss_get_invoices", {"customer_id": OWN}, n_inv, "0 invoices")
check("1 · no grant", "oss_remote_reboot_router", {"router_serial": "VSH6-004217", "conversation_id": "rls-probe"}, refused, "refused")
check("2 · wrong PIN", "crm_verify_identity", {"customer_id": OWN, "security_pin": "0000", "conversation_id": "rls-probe"},
      lambda o: "grant minted" if o.get("session_grant") else "no grant", "no grant")
g = check("3 · right PIN", "crm_verify_identity", {"customer_id": OWN, "security_pin": "4817", "conversation_id": "rls-probe"},
          lambda o: "grant minted" if o.get("session_grant") else "no grant", "grant minted")["session_grant"]
check("3 · own record", "crm_get_customer_profile", {"customer_id": OWN, "session_grant": g}, found, "found")
check("3 · own record", "bss_get_invoices", {"customer_id": OWN, "session_grant": g}, n_inv, "3 invoices")
check("4 · other customer", "crm_get_customer_profile", {"customer_id": OTHER, "session_grant": g}, found, "not found")
check("4 · other customer", "bss_get_invoices", {"customer_id": OTHER, "session_grant": g}, n_inv, "0 invoices")
check("4 · other customer", "bss_get_call_detail_records", {"customer_id": OTHER, "billing_period": "2026-09", "session_grant": g}, n_cdr, "0 call records")
check("4 · other customer", "oss_get_router_status", {"customer_id": OTHER, "session_grant": g}, found, "not found")
check("4 · other customer", "bss_create_billing_claim", {"customer_id": OTHER, "invoice_id": "INV-202609-000001", "amount_eur": 9.99, "reason": "probe",
                                                         "evidence": "probe", "session_grant": g}, refused, "refused")
check("4 · other customer", "oss_remote_reboot_router", {"router_serial": "VSH6-000001", "conversation_id": "rls-probe", "session_grant": g}, refused, "refused")

sp = app.service_principal_client_id
priv = lakebase.query("""SELECT t.obj, has_table_privilege(%s, t.obj, 'SELECT') AS can_select
                         FROM (VALUES ('serving.customer_360'), ('serving.billing_invoices'), ('serving.billing_cdrs'), ('serving.router_status'),
                                      ('serving.churn_scores'), ('agent_api.verified_sessions'), ('agent_api.customer_360'),
                                      ('agent_api.billing_invoices'), ('agent_api.churn_scores')) AS t(obj)""", (sp,))
attempts = lakebase.query("""SELECT verified, locked, count(*) AS n FROM agent_api.auth_attempts WHERE conversation_id = 'rls-probe'
                             GROUP BY 1, 2 ORDER BY 1""")

print(f"# Row-level security probe · deployed MCP server {app.url}\n")
print("Direct MCP calls (no agent, no gateway): what the database layer returns. Synthetic customers; the grant value is never printed.\n")
print("| step | call | result | expected | |\n|---|---|---|---|---|")
for r in rows:
    print("| " + " | ".join(r) + " |")
print(f"\n**{sum(r[4] == 'PASS' for r in rows)}/{len(rows)} checks passed.**\n")
print(f"Postgres privileges of the MCP app's role `{sp}`:\n\n| object | SELECT |\n|---|---|")
for p in priv:
    print(f"| `{p['obj']}` | {p['can_select']} |")
print("\nAudit trail written by `agent_api.verify_identity()` for this probe (PINs are never stored):\n\n| verified | locked | attempts |\n|---|---|---|")
for a in attempts:
    print(f"| {a['verified']} | {a['locked']} | {a['n']} |")
sys.exit(0 if all(r[4] == "PASS" for r in rows) else 1)
