"""AI Catalog access: Agent Registry (A2A-style cards), model routing policy and model prices (governed UC tables),
cached at startup. The orchestrator discovers specialists here by intent — adding an agent is a registry row."""
from __future__ import annotations

import json
import logging

from . import config, llm
from .workspace import sql, ws

log = logging.getLogger("care.registry")

AGENTS: list[dict] = []
ROUTING: list[dict] = []

_FALLBACK_AGENTS = [
    {"agent_id": "billing_agent", "name": "Billing AI Agent", "version": "1.0.0", "status": "production", "domain": "billing",
     "skills": ["invoice_comparison", "wrong_charge_detection", "billing_claim_registration"],
     "handles_intents": ["billing_query", "billing_dispute"], "specialist_model_service": config.MS["billing"]},
    {"agent_id": "tech_support_agent", "name": "Technical Support AI Agent", "version": "1.0.0", "status": "production", "domain": "tech_support",
     "skills": ["router_diagnostics", "rag_troubleshooting", "remote_actions"],
     "handles_intents": ["wifi_issue", "fibre_outage", "tv_issue"], "specialist_model_service": config.MS["wifi"]},
]


def load() -> None:
    global AGENTS, ROUTING
    try:
        rows = sql(f"SELECT * FROM {config.CATALOG}.ai.agent_registry")
        for r in rows:
            for k in ("skills", "handles_intents", "tools", "knowledge_sources", "guardrails"):
                r[k] = json.loads(r[k]) if isinstance(r.get(k), str) else (r.get(k) or [])
            r["agent_card"] = json.loads(r["agent_card"]) if r.get("agent_card") else None
        AGENTS = rows
        ROUTING = sql(f"SELECT * FROM {config.CATALOG}.ai.model_routing_policy")
        for p in sql(f"SELECT model, eur_per_1m_input_tokens, eur_per_1m_output_tokens FROM {config.CATALOG}.ai.model_prices"):
            llm.PRICES[p["model"]] = (float(p["eur_per_1m_input_tokens"]), float(p["eur_per_1m_output_tokens"]))
        log.info("registry loaded: %d agents, %d routing rules", len(AGENTS), len(ROUTING))
    except Exception as e:
        log.warning("registry fallback (%s)", e)
        AGENTS = _FALLBACK_AGENTS
    load_routes()


def load_routes() -> None:
    """Primary destinations of each model service, from the deployed gateway config (the reported `model` may be the service)."""
    try:
        w = ws()
        for ms in w.ai_gateway.list_model_services(parent=f"schemas/{config.CATALOG}.ai"):
            full = w.ai_gateway.get_model_service(name=ms.name).as_dict()
            dests = ((full.get("config") or {}).get("routing") or {}).get("destinations") or []
            llm.ROUTES[ms.name.replace("model-services/", "")] = [
                (llm.canonical_model(d.get("name")) or d.get("name"), int(d.get("traffic_percentage") or 0)) for d in dests]
        log.info("gateway routes loaded: %s", {k.split(".")[-1]: v for k, v in llm.ROUTES.items()})
    except Exception as e:
        log.warning("gateway routes not loaded (%s): served models fall back to the response's model field", e)


def domain_for_intent(intent: str | None) -> str | None:
    for a in AGENTS or _FALLBACK_AGENTS:
        if intent in (a.get("handles_intents") or []):
            return a.get("domain")
    return None


def discover(intents: list[str]) -> list[dict]:
    """Dynamic agent discovery: production agents whose cards declare they handle the intents."""
    return [a for a in AGENTS or _FALLBACK_AGENTS
            if a.get("status") == "production" and a["agent_id"] != "orchestrator" and set(intents) & set(a.get("handles_intents") or [])]
