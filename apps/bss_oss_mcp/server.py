"""Viewo Telecom · BSS / CRM / OSS tools exposed over MCP (Streamable HTTP), served from a Databricks App.

Data access is **Lakebase (Postgres)**, not the SQL warehouse:
  - reads  → `serving.*` synced tables (UC gold → Lakebase, kept fresh by the Lakeflow job), through the row-level-secured
             `agent_api` views · single-digit ms lookups
  - writes → `bss_ops.*` tables owned by this app's service principal (claims, tickets, remote actions),
             streamed back to Unity Catalog with Lakehouse Sync for analytics (dashboard, Genie).

Identity is two deterministic steps: `crm_identify_by_national_id` finds the caller by the hash of their DNI (no name is used
before that), then `crm_verify_identity` hashes the PIN the customer said and compares it with the stored hash. Agents never see a
stored DNI or PIN.

Row-level security (lakebase/agent_rls.sql): this app's Postgres role cannot read the `serving` tables. A correct PIN mints a
session grant; every customer read runs with that grant through `agent_api` views that return only the verified caller's rows,
and the write tools refuse a customer, invoice or router that is not the caller's. The agent runtime attaches the grant in code
(`session_grant`), the models never see it.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import db

CLAIM_AUTO_APPROVAL_LIMIT_EUR = float(os.getenv("CLAIM_AUTO_APPROVAL_LIMIT_EUR", "50"))
DEMO_CONTROLS = os.getenv("VIEWO_DEMO_CONTROLS", "off") == "on"  # enables ops_reset_demo (demo workspace only)
DEMO_ROUTER = os.getenv("VIEWO_DEMO_ROUTER", "VSH6-004217")      # golden customer's router
# The Databricks Apps proxy authenticates the caller and forwards the public app hostname. FastMCP turns on DNS-rebinding
# protection by default for localhost, which then answers every public Host header with 421 Misdirected Request.
mcp = FastMCP("viewo-bss-oss", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


def _clean(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


def q(sql: str, *params) -> tuple[list[dict], float]:
    t0 = time.perf_counter()
    rows = db.query(sql, params)
    return [_clean(r) for r in rows], round((time.perf_counter() - t0) * 1000, 1)


def qs(session_grant: str | None, sql: str, *params) -> tuple[list[dict], float]:
    """A read scoped to the verified caller of the session (agent_api views)."""
    t0 = time.perf_counter()
    rows = db.query_as_session(session_grant, sql, params)
    return [_clean(r) for r in rows], round((time.perf_counter() - t0) * 1000, 1)


NOT_THE_CALLER = {"error": "not the verified caller of this session: refused by row-level security", "refused": True}


def _j(s: str | None) -> Any:
    return json.loads(s) if s else None


# ------------------------------------------------------------------------------------------------ CRM
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def normalize_dni(value: str) -> str | None:
    """Spanish DNI = 8 digits + control letter (digits mod 23). Returns the canonical form, or None if the checksum fails."""
    v = "".join(ch for ch in value if ch.isalnum()).upper()
    if len(v) != 9 or not v[:8].isdigit() or DNI_LETTERS[int(v[:8]) % 23] != v[8]:
        return None
    return v


@mcp.tool()
def crm_identify_by_national_id(national_id: str) -> dict:
    """Identify the caller by their national ID (Spanish DNI). The checksum is validated in code and only a SHA-256 hash is
    compared (the raw DNI is never stored outside bronze). Returns minimal, non-sensitive data; the caller is NOT verified yet."""
    dni = normalize_dni(national_id)
    if not dni:
        return {"found": False, "valid_format": False}
    rows, ms = q("SELECT * FROM agent_api.identify_by_national_id(%s)", hashlib.sha256(dni.encode()).hexdigest())
    return {"found": bool(rows), "valid_format": True, **(rows[0] if rows else {}), "lakebase_ms": ms}


@mcp.tool()
def crm_verify_identity(customer_id: str, security_pin: str, conversation_id: str | None = None) -> dict:
    """Deterministic identity check: hash(customer_id:PIN) against the stored hash. Verified → a session grant that unlocks this
    customer's rows (and only theirs) for 30 minutes; 5 wrong PINs in 15 minutes lock self-service verification."""
    pin = "".join(ch for ch in security_pin if ch.isdigit())
    h = hashlib.sha256(f"{customer_id}:{pin}".encode()).hexdigest()
    rows, ms = q("SELECT agent_api.verify_identity(%s, %s, %s) AS session_grant", customer_id, h, conversation_id)
    grant = rows[0]["session_grant"] if rows else None
    return {"customer_id": customer_id, "verified": bool(grant), **({"session_grant": grant} if grant else {}), "lakebase_ms": ms}


@mcp.tool()
def crm_get_customer_profile(customer_id: str, session_grant: str | None = None) -> dict:
    """Customer 360 for a VERIFIED customer: plan, products, lines, router, value tier, NPS and the churn propensity predicted by the
    UC champion model (risk, band, top drivers, model version) — no raw PII."""
    rows, ms = qs(session_grant, """SELECT c.customer_id, full_name, segment, plan_id, plan_name, plan_fee_eur, unlimited_national_calls, city, region,
                           eircode, tenure_months, value_tier, preferred_channel, nps_last, iban_last4, bank_name, line_count, lines_json,
                           products_json, router_serial, router_model, s.churn_risk, s.risk_band AS churn_risk_band,
                           s.top_drivers AS churn_drivers_json, s.model_name AS churn_model, s.model_version AS churn_model_version
                    FROM agent_api.customer_360 c LEFT JOIN agent_api.churn_scores s ON s.customer_id = c.customer_id
                    WHERE c.customer_id = %s""", customer_id)
    if not rows:
        return {"found": False}
    c = rows[0]
    c["lines"], c["products"] = _j(c.pop("lines_json")) or [], _j(c.pop("products_json")) or []
    c["churn_drivers"] = _j(c.pop("churn_drivers_json")) or []
    c["iban_masked"] = f"IE** **** **** **** {c.pop('iban_last4')}"
    return {"found": True, **c, "lakebase_ms": ms}


# ------------------------------------------------------------------------------------------------ BSS
@mcp.tool()
def bss_get_invoices(customer_id: str, last_n: int = 3, session_grant: str | None = None) -> dict:
    """Latest invoices (headers, VAT included) newest first, with document-AI evidence when the PDF bill was processed."""
    rows, ms = qs(session_grant, """SELECT invoice_id, billing_period, issue_date, due_date, connectivity_eur, tv_eur, mobile_eur, usage_eur, other_fees_eur,
                           promotions_eur, total_eur, vat_eur, status, pdf_path, pdf_extraction_json, pdf_pages_json
                    FROM agent_api.billing_invoices WHERE customer_id = %s ORDER BY billing_period DESC LIMIT %s""", customer_id, min(int(last_n), 6))
    for r in rows:
        ext, pages = _j(r.pop("pdf_extraction_json")), _j(r.pop("pdf_pages_json"))
        if ext:
            resp = ext.get("response") or {}
            r["pdf_evidence"] = {
                "account_holder_on_bill": (resp.get("account_holder") or {}).get("value"),
                "total_on_bill_eur": (resp.get("total_eur") or {}).get("value"),
                "usage_on_bill_eur": (resp.get("usage_eur") or {}).get("value"),
                "out_of_bundle_calls": [{k: (v or {}).get("value") for k, v in call.items()} for call in resp.get("out_of_bundle_calls") or []],
                "citation_ids": {k: (resp.get(k) or {}).get("citation_ids") for k in ("total_eur", "usage_eur", "account_holder")}
                                | {"out_of_bundle_calls": [((c.get("amount_ex_vat_eur") or {}).get("citation_ids")) for c in resp.get("out_of_bundle_calls") or []]},
            }
            r["citations"] = (ext.get("metadata") or {}).get("citations")  # bounding boxes, used by the UI to highlight the PDF
            r["pages"] = pages
    return {"customer_id": customer_id, "invoices": rows, "lakebase_ms": ms}


@mcp.tool()
def bss_get_invoice_lines(invoice_id: str, session_grant: str | None = None) -> dict:
    """Charge lines of one invoice (section, concept, amount incl./excl. VAT, phone line)."""
    rows, ms = qs(session_grant, "SELECT lines_json FROM agent_api.billing_invoices WHERE invoice_id = %s", invoice_id)
    return {"invoice_id": invoice_id, "lines": _j(rows[0]["lines_json"]) if rows else [], "lakebase_ms": ms}


@mcp.tool()
def bss_get_call_detail_records(customer_id: str, billing_period: str | None = None, only_charged: bool = True,
                                session_grant: str | None = None) -> dict:
    """Rated CDRs (calls) for a billing period 'YYYY-MM' (default: latest). only_charged=True returns calls with a charge > 0."""
    if not billing_period:
        p, _ = qs(session_grant, "SELECT max(billing_period) AS p FROM agent_api.billing_cdrs WHERE customer_id = %s", customer_id)
        billing_period = p[0]["p"] if p else None
    rows, ms = qs(session_grant, f"""SELECT cdr_id, msisdn, call_start, duration_s, destination_type, called_number, rating_code, rating_code_description,
                            rating_code_status, charge_eur_ex_vat, charge_eur_inc_vat, unlimited_national_calls
                     FROM agent_api.billing_cdrs WHERE customer_id = %s AND billing_period = %s {"AND charge_eur_ex_vat > 0" if only_charged else ""}
                     ORDER BY call_start LIMIT 200""", customer_id, billing_period)
    return {"customer_id": customer_id, "billing_period": billing_period, "cdrs": rows, "lakebase_ms": ms}


@mcp.tool()
def bss_get_price_changes(customer_id: str, session_grant: str | None = None) -> dict:
    """Price changes that applied to the customer's plan, with effective date, notification date and contractual reason."""
    rows, ms = qs(session_grant, "SELECT price_changes_json FROM agent_api.customer_360 WHERE customer_id = %s", customer_id)
    return {"customer_id": customer_id, "price_changes": _j(rows[0]["price_changes_json"]) if rows else [], "lakebase_ms": ms}


@mcp.tool()
def bss_get_tariff_plan(customer_id: str, session_grant: str | None = None) -> dict:
    """The customer's tariff plan: name, monthly fee, and whether national calls are unlimited (included)."""
    rows, ms = qs(session_grant, "SELECT plan_id, plan_name, plan_fee_eur, unlimited_national_calls FROM agent_api.customer_360 WHERE customer_id = %s",
                  customer_id)
    return {**(rows[0] if rows else {}), "lakebase_ms": ms}


@mcp.tool()
def bss_create_billing_claim(customer_id: str, invoice_id: str, amount_eur: float, reason: str, evidence: str,
                             cdr_id: str | None = None, conversation_id: str | None = None, created_by_agent: str = "billing_agent",
                             session_grant: str | None = None) -> dict:
    """WRITE · Register a billing claim (refund) in the BSS. Auto-approved up to the policy limit; above it, pending human approval.
    Idempotent per call record: if a claim already exists for the same customer and CDR, that claim is returned (already_registered)
    and nothing is refunded twice. Only for the verified caller's own invoice (row-level security)."""
    own, _ = qs(session_grant, "SELECT 1 FROM agent_api.billing_invoices WHERE customer_id = %s AND invoice_id = %s", customer_id, invoice_id)
    if not own:
        return NOT_THE_CALLER
    claim_id = f"CLM-{uuid.uuid4().hex[:8].upper()}"
    approved = float(amount_eur) <= CLAIM_AUTO_APPROVAL_LIMIT_EUR
    status, channel = ("approved_auto_refund", "credit on next bill") if approved else ("pending_human_approval", None)
    # One statement: return the existing claim for this CDR, or insert a new one (the partial unique index in db.py closes the
    # remaining race between two concurrent calls).
    sql_claim = """WITH existing AS (
                         SELECT claim_id, status, amount_eur, refund_channel FROM bss_ops.billing_claims
                         WHERE customer_id = %s AND cdr_id = %s AND cdr_id IS NOT NULL ORDER BY created_at LIMIT 1),
                       ins AS (
                         INSERT INTO bss_ops.billing_claims (claim_id, customer_id, invoice_id, cdr_id, amount_eur, reason, evidence, status,
                                                             refund_channel, conversation_id, created_by_agent, created_at)
                         SELECT %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now() WHERE NOT EXISTS (SELECT 1 FROM existing)
                         RETURNING claim_id, status, amount_eur, refund_channel)
                       SELECT *, false AS already_registered FROM ins UNION ALL SELECT *, true FROM existing"""
    params = (customer_id, cdr_id, claim_id, customer_id, invoice_id, cdr_id, round(float(amount_eur), 2), reason[:500], evidence[:4000],
              status, channel, conversation_id, created_by_agent)
    try:
        rows = db.query(sql_claim, params)
    except Exception as e:  # a concurrent call inserted the same CDR first → the retry returns that claim
        if "billing_claims_one_per_cdr" not in str(e):
            raise
        rows = db.query(sql_claim, params)
    r = _clean(rows[0])
    return {"claim_id": r["claim_id"], "status": r["status"], "amount_eur": r["amount_eur"], "refund_channel": r["refund_channel"],
            "already_registered": bool(r["already_registered"])}


@mcp.tool()
def crm_create_retention_followup(customer_id: str, churn_risk: float, model_version: str, reason: str, drivers: list[str] | None = None,
                                  conversation_id: str | None = None, session_grant: str | None = None) -> dict:
    """WRITE · Ask the loyalty team to call back a verified customer the churn model rates high-risk after a service failure.
    Idempotent per conversation. Never said to the customer; streamed to Unity Catalog with Lakehouse Sync."""
    own, _ = qs(session_grant, "SELECT 1 FROM agent_api.customer_360 WHERE customer_id = %s", customer_id)
    if not own:
        return NOT_THE_CALLER
    rows = db.query("""INSERT INTO bss_ops.retention_followups (followup_id, customer_id, churn_risk, model_version, drivers, reason, conversation_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (customer_id, conversation_id) DO NOTHING RETURNING followup_id""",
                    (f"RET-{uuid.uuid4().hex[:8].upper()}", customer_id, round(float(churn_risk), 4), model_version, json.dumps(drivers or []),
                     reason[:500], conversation_id))
    return {"followup_id": rows[0]["followup_id"] if rows else None, "already_registered": not rows, "queue": "loyalty_callback"}


# ------------------------------------------------------------------------------------------------ OSS
@mcp.tool()
def oss_get_router_status(customer_id: str, conversation_id: str | None = None, session_grant: str | None = None) -> dict:
    """Live router status: LEDs, firmware, connected WiFi clients, last 48 h of events, matching known issue and area incident."""
    rows, ms = qs(session_grant, """SELECT router_serial, model, region, eircode, firmware_version, last_event_ts, last_event, power_led, fibre_led, wifi_led,
                           wifi_clients, events_48h_json, known_issue_id, known_issue_symptom, known_issue_resolution, remote_fix_success_rate,
                           area_incident_id, area_incident_description FROM agent_api.router_status WHERE customer_id = %s""", customer_id)
    if not rows:
        return {"found": False}
    r = rows[0]
    r["events_48h"] = _j(r.pop("events_48h_json")) or []
    # A remote reboot executed in THIS conversation is reflected immediately (scoped by conversation so demos never leak state).
    if conversation_id:
        act, _ = q("""SELECT action_id, executed_at FROM bss_ops.remote_actions WHERE router_serial = %s AND conversation_id = %s
                      AND action = 'remote_reboot' ORDER BY executed_at DESC LIMIT 1""", r["router_serial"], conversation_id)
        if act:
            r.update(wifi_led="green", wifi_clients=9, last_event="REMOTE_REBOOT_COMPLETED", last_event_ts=act[0]["executed_at"])
            r["events_48h"].append({"ts": act[0]["executed_at"], "event": "REMOTE_REBOOT_COMPLETED", "wifi_led": "green", "wifi_clients": 9,
                                    "firmware": r["firmware_version"], "detail": f"remote reboot {act[0]['action_id']} — WLAN radio up"})
    return {"found": True, **r, "lakebase_ms": ms}


@mcp.tool()
def oss_check_network_incidents(customer_id: str, session_grant: str | None = None) -> dict:
    """Open network incidents (outages, fibre cuts, maintenance) in the customer's area."""
    rows, ms = qs(session_grant, "SELECT eircode, region, area_incident_id, area_incident_description FROM agent_api.router_status WHERE customer_id = %s",
                  customer_id)
    r = rows[0] if rows else {}
    incidents = [{"incident_id": r["area_incident_id"], "description": r["area_incident_description"]}] if r.get("area_incident_id") else []
    return {"area": r.get("eircode"), "region": r.get("region"), "open_incidents": incidents, "mass_outage": bool(incidents), "lakebase_ms": ms}


@mcp.tool()
def oss_get_known_issues(router_model: str, firmware_version: str) -> dict:
    """Known issues open for a router model + firmware version, with resolution, remote-fix success rate and current blast radius.
    Aggregate over the base (no customer data), so it needs no session grant."""
    rows, ms = q("SELECT * FROM agent_api.known_issue_exposure(%s, %s)", router_model, firmware_version)
    affected = sum(r.pop("routers_currently_affected") or 0 for r in rows)
    return {"router_model": router_model, "firmware_version": firmware_version, "known_issues": rows,
            "routers_currently_affected": affected, "lakebase_ms": ms}


@mcp.tool()
def oss_remote_reboot_router(router_serial: str, conversation_id: str | None = None, requested_by_agent: str = "tech_support_agent",
                             session_grant: str | None = None) -> dict:
    """WRITE · Remote reboot of the customer's router. REQUIRES explicit customer consent (enforced by the calling agent).
    Only the verified caller's own router (row-level security)."""
    own, _ = qs(session_grant, "SELECT 1 FROM agent_api.router_status WHERE router_serial = %s", router_serial)
    if not own:
        return NOT_THE_CALLER
    action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
    db.execute("""INSERT INTO bss_ops.remote_actions (action_id, router_serial, action, status, conversation_id, requested_by_agent, executed_at)
                  VALUES (%s, %s, 'remote_reboot', 'completed', %s, %s, now())""", (action_id, router_serial, conversation_id, requested_by_agent))
    return {"action_id": action_id, "router_serial": router_serial, "action": "remote_reboot", "status": "completed", "duration_s": 174}


@mcp.tool()
def oss_open_tech_ticket(customer_id: str, router_serial: str, category: str, description: str, actions_taken: str, status: str = "resolved",
                         priority: str = "medium", conversation_id: str | None = None, created_by_agent: str = "tech_support_agent",
                         session_grant: str | None = None) -> dict:
    """WRITE · Open (or open-and-resolve) a technical ticket with the diagnosis and the actions taken (verified caller only)."""
    own, _ = qs(session_grant, "SELECT 1 FROM agent_api.customer_360 WHERE customer_id = %s", customer_id)
    if not own:
        return NOT_THE_CALLER
    ticket_id = f"TKT-{uuid.uuid4().hex[:8].upper()}"
    db.execute("""INSERT INTO bss_ops.tech_tickets (ticket_id, customer_id, router_serial, category, description, actions_taken, status, priority,
                                                    conversation_id, created_by_agent, created_at)
                  VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())""",
               (ticket_id, customer_id, router_serial, category, description[:1000], actions_taken[:1000], status, priority, conversation_id,
                created_by_agent))
    return {"ticket_id": ticket_id, "status": status, "priority": priority}


@mcp.tool()
def ops_recent_activity(limit: int = 8) -> dict:
    """SUPERVISOR · Latest claims and tickets created by the AI agents (for the governance console; not assigned to any agent)."""
    claims, ms = q("""SELECT claim_id, customer_id, invoice_id, amount_eur, status, created_by_agent, created_at
                      FROM bss_ops.billing_claims ORDER BY created_at DESC LIMIT %s""", min(int(limit), 50))
    tickets, _ = q("""SELECT ticket_id, customer_id, category, status, created_by_agent, created_at
                      FROM bss_ops.tech_tickets ORDER BY created_at DESC LIMIT %s""", min(int(limit), 50))
    return {"claims": claims, "tickets": tickets, "lakebase_ms": ms}


@mcp.tool()
def ops_demo_state() -> dict:
    """SUPERVISOR · Demo control: what the agents will see for the golden router and how many demo writes exist (not assigned to any agent)."""
    router, ms = q("SELECT * FROM agent_api.demo_router_state(%s)", DEMO_ROUTER)
    r = router[0] if router else {}
    failure = next((e["ts"] for e in _j(r.pop("events_48h_json", None)) or [] if e.get("event") == "WLAN_RADIO_INIT_FAILED"), None)
    counts, _ = q("""SELECT (SELECT count(*) FROM bss_ops.billing_claims) AS claims, (SELECT count(*) FROM bss_ops.tech_tickets) AS tickets,
                            (SELECT count(*) FROM bss_ops.remote_actions) AS remote_actions""")
    return {"golden_router": {**r, "wifi_failure_ts": failure}, "writes": counts[0] if counts else {}, "reset_enabled": DEMO_CONTROLS,
            "lakebase_ms": ms}


@mcp.tool()
def ops_reset_demo() -> dict:
    """SUPERVISOR · Demo control: delete every claim, ticket and remote action written by the agents, so the demo starts from zero.
    Only when the server runs with VIEWO_DEMO_CONTROLS=on; not assigned to any agent. Lakehouse Sync keeps the history in Unity Catalog."""
    if not DEMO_CONTROLS:
        return {"reset": False, "error": "demo controls are disabled on this server (VIEWO_DEMO_CONTROLS)"}
    deleted = {}
    for t in ("billing_claims", "tech_tickets", "remote_actions", "retention_followups"):
        rows, _ = q(f"WITH d AS (DELETE FROM bss_ops.{t} RETURNING 1) SELECT count(*) AS n FROM d")
        deleted[t] = rows[0]["n"] if rows else 0
    return {"reset": True, "deleted": deleted}


@mcp.tool()
def health() -> dict:
    """Liveness + Lakebase round-trip time."""
    rows, ms = q("SELECT agent_api.serving_health() AS customers")
    return {"status": "ok", "customers": rows[0]["customers"] if rows else None, "lakebase_ms": ms}


app = mcp.streamable_http_app()
# Warm the Lakebase pool + OAuth token in every worker so the first customer lookup is not a cold start.
threading.Thread(target=lambda: db.query("SELECT 1"), daemon=True).start()

if __name__ == "__main__":
    import uvicorn

    db.init_schema()
    uvicorn.run("server:app", host="0.0.0.0", port=int(os.getenv("DATABRICKS_APP_PORT", "8000")), workers=int(os.getenv("MCP_WORKERS", "4")))
