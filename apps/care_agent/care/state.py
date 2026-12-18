"""Agent state + operational telemetry in Lakebase (schema `agent_state`, owned by this app's service principal).

  agent_state.sessions       short-term memory: full Session per conversation (JSONB), reloaded on any instance/restart
  agent_state.conversations  one row per conversation (business KPIs: containment, refunds, truck rolls avoided, cost)
  agent_state.agent_steps    one row per agent step (LLM / tool / RAG / guardrail) with model, tokens, latency, cost

Lakehouse Sync streams conversations + agent_steps back to Unity Catalog (viewo_care.ops.lb_*_history), where the
dashboard and the Genie agent read them next to the pilot history. Writing here instead of the SQL warehouse keeps
the hot path at single-digit milliseconds.
"""
from __future__ import annotations

import json
import logging
import time

from psycopg.types.json import Jsonb

from . import config
from .events import TurnContext
from .lakebase import execute, query

log = logging.getLogger("care.state")

DDL = [
    "CREATE SCHEMA IF NOT EXISTS agent_state",
    """CREATE TABLE IF NOT EXISTS agent_state.sessions (
         session_id text PRIMARY KEY, state jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS agent_state.conversations (
         conversation_id text PRIMARY KEY, started_at timestamptz NOT NULL, updated_at timestamptz NOT NULL, channel text,
         customer_id text, verified boolean, primary_intent text, intents jsonb, multi_intent boolean, resolution text, turns int,
         sentiment_start text, sentiment_end text, ai_cost_eur numeric(12,6), tokens int, refunded_eur numeric(10,2),
         human_cost_avoided_eur numeric(10,2), truck_roll_avoided boolean, guardrail_triggers int, trace_ids jsonb, source text)""",
    """CREATE TABLE IF NOT EXISTS agent_state.agent_steps (
         conversation_id text NOT NULL, step_no int NOT NULL, step_ts timestamptz NOT NULL, agent text, step_type text, step_name text,
         model_service text, model text, input_tokens int, output_tokens int, latency_ms int, cost_eur numeric(12,6), status text,
         PRIMARY KEY (conversation_id, step_no))""",
    "ALTER TABLE agent_state.conversations REPLICA IDENTITY FULL",
    "ALTER TABLE agent_state.agent_steps REPLICA IDENTITY FULL",
    "ALTER TABLE agent_state.sessions REPLICA IDENTITY FULL",
]


def init_schema() -> None:
    for stmt in DDL:
        execute(stmt)


def load_session(session_id: str):
    from .agents.orchestrator import Session
    rows = query("SELECT state FROM agent_state.sessions WHERE session_id = %s", (session_id,))
    return Session.from_json(rows[0]["state"]) if rows else None


def save_session(s) -> None:
    execute("""INSERT INTO agent_state.sessions (session_id, state, updated_at) VALUES (%s, %s, now())
               ON CONFLICT (session_id) DO UPDATE SET state = EXCLUDED.state, updated_at = now()""", (s.session_id, Jsonb(json.loads(s.to_json()))))


def save_turn(ctx: TurnContext, s) -> None:
    """Persist session memory + step log + conversation KPIs. Never breaks the conversation."""
    try:
        save_session(s)
        base = s.steps - len(ctx.steps)
        for i, st in enumerate(ctx.steps, 1):
            execute("""INSERT INTO agent_state.agent_steps VALUES (%s, %s, now(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (s.session_id, base + i, st.agent, st.step_type, st.step_name, st.model_service, st.model, st.input_tokens,
                     st.output_tokens, st.latency_ms, st.cost_eur, st.status))
        domains = [d for d in s.domains_seen if d]
        needed = {"billing": "billing_agent", "tech_support": "tech_support_agent"}
        resolved = bool(domains) and all(s.resolved.get(needed[d]) for d in domains if d in needed)
        avoided = config.HUMAN_COST_PER_CONTACT_EUR.get(s.channel, 4.80) if resolved else 0.0
        c = s.customer or s.customer_hint or {}
        execute("""INSERT INTO agent_state.conversations VALUES (%s, to_timestamp(%s), now(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                                                %s, %s, %s, %s, 'live_demo')
                   ON CONFLICT (conversation_id) DO UPDATE SET updated_at = now(), customer_id = EXCLUDED.customer_id, verified = EXCLUDED.verified,
                     primary_intent = EXCLUDED.primary_intent, intents = EXCLUDED.intents, multi_intent = EXCLUDED.multi_intent,
                     resolution = EXCLUDED.resolution, turns = EXCLUDED.turns, sentiment_end = EXCLUDED.sentiment_end, ai_cost_eur = EXCLUDED.ai_cost_eur,
                     tokens = EXCLUDED.tokens, refunded_eur = EXCLUDED.refunded_eur, human_cost_avoided_eur = EXCLUDED.human_cost_avoided_eur,
                     truck_roll_avoided = EXCLUDED.truck_roll_avoided, guardrail_triggers = EXCLUDED.guardrail_triggers, trace_ids = EXCLUDED.trace_ids""",
                (s.session_id, s.started_at, s.channel, c.get("customer_id"), s.verified, s.intents_seen[0] if s.intents_seen else None,
                 Jsonb(s.intents_seen), len(s.intents_seen) > 1, "contained" if resolved else "in_progress", s.turns,
                 s.sentiments[0] if s.sentiments else None, s.sentiments[-1] if s.sentiments else None, round(s.cost_eur, 6),
                 s.tokens_in + s.tokens_out, round(s.refunded_eur, 2), avoided, s.truck_roll_avoided, s.guardrail_triggers, Jsonb(s.trace_ids)))
    except Exception as e:  # observability must never break the customer conversation
        log.warning("persist failed: %s", e)


def recent_activity(limit: int = 8) -> dict:
    """Live operational view for the Governance tab, straight from Lakebase."""
    t0 = time.perf_counter()
    conv = query("""SELECT conversation_id, started_at, primary_intent, resolution, turns, ai_cost_eur, refunded_eur, truck_roll_avoided, trace_ids
                    FROM agent_state.conversations ORDER BY started_at DESC LIMIT %s""", (limit,))
    out = {"conversations": conv, "claims": [], "tickets": []}
    try:  # claims/tickets live in bss_ops, owned by the MCP app → read through its supervisor tool, not cross-app grants
        from .tools import _call_sync
        out.update({k: v for k, v in _call_sync("ops_recent_activity", {"limit": limit}).items() if k in ("claims", "tickets")})
    except Exception as e:
        log.info("ops activity unavailable: %s", e)
    out["lakebase_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out


AGENT_STATE_TABLES = ("sessions", "conversations", "agent_steps")


def demo_counts() -> dict:
    """Rows in this app's schema (Demo control tab)."""
    rows = query("SELECT " + ", ".join(f"(SELECT count(*) FROM agent_state.{t}) AS {t}" for t in AGENT_STATE_TABLES))
    return rows[0] if rows else {}


def reset_demo() -> dict:
    """Demo control: empty this app's Lakebase schema (session memory + live conversation log) so the demo starts from zero.
    MLflow traces and the Lakehouse Sync history in Unity Catalog are kept: the audit trail survives the reset."""
    deleted = {}
    for t in AGENT_STATE_TABLES:
        rows = query(f"WITH d AS (DELETE FROM agent_state.{t} RETURNING 1) SELECT count(*) AS n FROM d")
        deleted[t] = rows[0]["n"] if rows else 0
    return deleted
