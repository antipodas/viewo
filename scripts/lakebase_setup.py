"""One-time Lakebase wiring that the bundle cannot declare yet (idempotent).

1. Row-level security for the agents (lakebase/agent_rls.sql): the MCP app's Postgres role gets NO access to the `serving` synced
   tables, only to the `agent_api` schema — identify/verify functions and views that return the verified caller's rows only.
2. Create Lakehouse Sync (CDF) configs so the operational schemas written by the apps stream back to Unity Catalog:
     bss_ops     (claims, tickets, remote actions — owned by viewo-bss-oss-mcp)
     agent_state (sessions, conversations, agent steps — owned by viewo-care-agent)
   → viewo_care.ops.lb_<table>_history (SCD2-style change history) → observability views.

Run AFTER both apps are deployed and started (each app's service principal must create and own its schema first).
Usage: DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/lakebase_setup.py
"""
import os
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import AlreadyExists, ResourceAlreadyExists
from databricks.sdk.service.postgres import CdfConfig

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "bss_oss_mcp"))
import lakebase  # noqa: E402

PROJECT, BRANCH = "viewo-care", "production"
AGENT_VIEWS = ("customer_360", "billing_invoices", "billing_cdrs", "router_status", "churn_scores")
DB = f"projects/{PROJECT}/branches/{BRANCH}/databases/databricks-postgres"
w = WorkspaceClient(profile=os.environ["DATABRICKS_CONFIG_PROFILE"])
mcp_sp = w.apps.get("viewo-bss-oss-mcp").service_principal_client_id

lakebase.execute((Path(__file__).resolve().parent.parent / "lakebase" / "agent_rls.sql").read_text())
for stmt in (f'ALTER DEFAULT PRIVILEGES IN SCHEMA serving REVOKE SELECT ON TABLES FROM "{mcp_sp}"',
             f'REVOKE SELECT ON ALL TABLES IN SCHEMA serving FROM "{mcp_sp}"', f'REVOKE USAGE ON SCHEMA serving FROM "{mcp_sp}"',
             f'GRANT USAGE ON SCHEMA agent_api TO "{mcp_sp}"',
             f'GRANT SELECT ON {", ".join(f"agent_api.{v}" for v in AGENT_VIEWS)} TO "{mcp_sp}"',
             f'GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA agent_api TO "{mcp_sp}"'):
    lakebase.execute(stmt)
print("agent row-level security applied: serving.* closed to", mcp_sp, "→ agent_api views + identity functions only")

for pg_schema in ("bss_ops", "agent_state"):
    try:
        w.postgres.create_cdf_config(parent=DB, cdf_config=CdfConfig(catalog="viewo_care", schema="ops", postgres_schema=pg_schema),
                                     cdf_config_id=f"sync_{pg_schema}").wait()
        print("Lakehouse Sync created for", pg_schema)
    except (AlreadyExists, ResourceAlreadyExists):
        print("Lakehouse Sync already configured for", pg_schema)
