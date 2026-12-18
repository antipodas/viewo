"""Operational schema owned by the MCP app's service principal (created on startup, idempotent).

REPLICA IDENTITY FULL is required by Lakehouse Sync, which streams every change of these tables back to Unity Catalog
(viewo_care.ops.lb_<table>_history) for the dashboard and the Genie agent.
"""
from lakebase import execute, pool, query  # noqa: F401  (re-exported for server.py)


def query_as_session(session_grant: str | None, sql: str, params=()) -> list[dict]:
    """Run a read inside the agent's verified session: the grant is set for this transaction only, and the agent_api views return
    the rows of the customer bound to it — no grant, or another customer's id, returns nothing (lakebase/agent_rls.sql)."""
    with pool().connection() as c, c.transaction():
        c.execute("SELECT set_config('viewo.session_grant', %s, true)", (session_grant or "",))
        cur = c.execute(sql, tuple(params))
        return cur.fetchall() if cur.description else []

DDL = [
    "CREATE SCHEMA IF NOT EXISTS bss_ops",
    """CREATE TABLE IF NOT EXISTS bss_ops.billing_claims (
         claim_id text PRIMARY KEY, customer_id text NOT NULL, invoice_id text, cdr_id text, amount_eur numeric(10,2) NOT NULL,
         reason text, evidence text, status text NOT NULL, refund_channel text, conversation_id text, created_by_agent text,
         created_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS bss_ops.tech_tickets (
         ticket_id text PRIMARY KEY, customer_id text NOT NULL, router_serial text, category text, description text, actions_taken text,
         status text NOT NULL, priority text, conversation_id text, created_by_agent text, created_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS bss_ops.remote_actions (
         action_id text PRIMARY KEY, router_serial text NOT NULL, action text NOT NULL, status text NOT NULL, conversation_id text,
         requested_by_agent text, executed_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS bss_ops.retention_followups (
         followup_id text PRIMARY KEY, customer_id text NOT NULL, churn_risk numeric(6,4) NOT NULL, model_version text, drivers text,
         reason text, status text NOT NULL DEFAULT 'open', conversation_id text, created_at timestamptz NOT NULL DEFAULT now(),
         UNIQUE (customer_id, conversation_id))""",
    "ALTER TABLE bss_ops.retention_followups REPLICA IDENTITY FULL",
    "CREATE INDEX IF NOT EXISTS remote_actions_conv ON bss_ops.remote_actions (router_serial, conversation_id)",
    "ALTER TABLE bss_ops.billing_claims REPLICA IDENTITY FULL",
    "ALTER TABLE bss_ops.tech_tickets REPLICA IDENTITY FULL",
    "ALTER TABLE bss_ops.remote_actions REPLICA IDENTITY FULL",
]


# One claim per call record. Created separately: it cannot be built while duplicates from before this rule exist — in that case the
# server keeps working (the claim tool checks first) and the index is created on the next start after "Reset the demo to zero".
CLAIM_PER_CDR = ("CREATE UNIQUE INDEX IF NOT EXISTS billing_claims_one_per_cdr ON bss_ops.billing_claims (customer_id, cdr_id) "
                 "WHERE cdr_id IS NOT NULL")


def init_schema() -> None:
    for stmt in DDL:
        execute(stmt)
    try:
        execute(CLAIM_PER_CDR)
    except Exception as e:  # duplicates left by earlier demo runs
        print(f"claim-per-CDR index not created yet: {e}")
