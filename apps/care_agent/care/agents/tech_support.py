"""Technical Support AI Agent.

1. Agentic evidence gathering over OSS tools (MCP → Lakebase) + RAG over the support manuals (AI Search).
2. Deterministic completeness check.
3. Hyper-contextualised RAG prompt → routed to wifi_support_llm (fast model + open-weights canary).
4. Remote action (router reboot) only after explicit customer consent (next turn).
"""
from __future__ import annotations

import asyncio
import json

import mlflow
from mlflow.entities import SpanType

from .. import config, guardrails, llm, prompts, tools
from ..events import TurnContext
from .base import first, tool_loop

AGENT = "tech_support_agent"
TOOLS = ["oss_get_router_status", "oss_check_network_incidents", "oss_get_known_issues", "kb_search"]
ROUTER_FIELDS = ("router_serial", "model", "firmware_version", "power_led", "fibre_led", "wifi_led", "wifi_clients", "last_event", "last_event_ts", "events_48h")


@mlflow.trace(name="tech_support_agent", span_type=SpanType.AGENT)
async def run(ctx: TurnContext, *, customer: dict, request: str, conversation_id: str) -> dict:
    cid = customer["customer_id"]
    ctx.emit("agent_start", agent=AGENT, task=request)
    system, pv = prompts.get("tech_planner")
    ctx.emit("prompt", agent=AGENT, prompt="tech_planner", version=pv)
    results = await tool_loop(ctx, agent=AGENT, system=system, tool_names=TOOLS, done=lambda r: all(k in r for k in TOOLS),
                              user=f"Customer {cid}, router {customer.get('router_serial')} ({customer.get('router_model')}). Issue: {request}")

    # ---- deterministic completeness check
    router = first(results, "oss_get_router_status") or await tools.call_tool(ctx, AGENT, "oss_get_router_status", {"customer_id": cid})
    missing = []
    if "oss_check_network_incidents" not in results:
        missing.append(("oss_check_network_incidents", {"customer_id": cid}))
    if not any(r["args"].get("firmware_version") == router.get("firmware_version") for r in results.get("oss_get_known_issues", [])):
        missing.append(("oss_get_known_issues", {"router_model": router.get("model"), "firmware_version": router.get("firmware_version")}))
    if "kb_search" not in results:
        missing.append(("kb_search", {"query": f"{request}. WiFi light {router.get('wifi_led')}, fibre light {router.get('fibre_led')}", "k": 4}))
    ctx.emit("completeness_check", agent=AGENT, missing=[m[0] for m in missing])
    outs = await asyncio.gather(*(tools.call_tool(ctx, AGENT, n, a) for n, a in missing))
    for (n, a), o in zip(missing, outs):
        results.setdefault(n, []).append({"args": a, "result": o})

    chunks, seen = [], set()
    for r in results.get("kb_search", []):
        for c in r["result"].get("results", []):
            if c["chunk_id"] not in seen:
                seen.add(c["chunk_id"])
                chunks.append(c)
    ctx.emit("rag", agent=AGENT, index=config.KB_INDEX, query_type="HYBRID",
             chunks=[{"chunk_id": c["chunk_id"], "section": c.get("section"), "source": c.get("source_type"), "page": c.get("page"), "score": c.get("score")} for c in chunks])
    evidence = {
        "router": {k: router.get(k) for k in ROUTER_FIELDS},
        "network_incidents": first(results, "oss_check_network_incidents"),
        "known_issues": first(results, "oss_get_known_issues"),
        "documentation": [{"chunk_id": c["chunk_id"], "section": c.get("section"), "page": c.get("page"), "text": c.get("chunk_to_retrieve")} for c in chunks],
    }

    spec, sv = prompts.get("tech_specialist")
    ctx.emit("routing", agent=AGENT, use_case="wifi_troubleshooting", model_service=config.MS["wifi"],
             policy="cost-latency · knowledge comes from the RAG context", prompt_version=sv)
    res = await llm.chat(ctx, agent=AGENT, step_name="diagnose_with_rag", service_key="wifi",
                         messages=[{"role": "system", "content": spec},
                                   {"role": "user", "content": f"Customer issue: {request}\nEVIDENCE:\n" + json.dumps(evidence, ensure_ascii=False, default=str)}],
                         max_tokens=1500, use_case="wifi_troubleshooting")
    diagnosis = res.json()
    # When the fault started is a fact from telemetry (UTC), not something to let the model restate: it sometimes returned the
    # time already converted to Irish time and the spoken reply then shifted it again ("11:07 pm" instead of "10:07 pm").
    if since := incident_start(router):
        diagnosis["since"] = since
    ctx.emit("analysis", agent=AGENT, analysis=diagnosis, served_model=res.served_model)
    ki = (evidence["known_issues"] or {}).get("known_issues") or []
    artifact = {"kind": "router_diagnosis", "router": evidence["router"], "diagnosis": diagnosis,
                "kb": [{"chunk_id": c["chunk_id"], "section": c.get("section"), "source": c.get("source_type"), "page": c.get("page")} for c in chunks],
                "known_issues": ki, "routers_currently_affected": (evidence["known_issues"] or {}).get("routers_currently_affected"),
                "incidents": evidence["network_incidents"]}
    ctx.emit("artifact", agent=AGENT, artifact=artifact)
    pending = None
    if (diagnosis.get("recommended_action") or {}).get("type") == "remote_reboot":
        pending = {"agent": AGENT, "action": "remote_reboot", "router_serial": router.get("router_serial"), "customer_id": cid,
                   "diagnosis": diagnosis.get("diagnosis"), "root_cause": diagnosis.get("root_cause")}
    ctx.emit("agent_end", agent=AGENT, summary=diagnosis.get("diagnosis"))
    return {"agent": AGENT, "status": "ok", "analysis": diagnosis, "pending_action": pending, "served_model": res.served_model}


@mlflow.trace(name="tech_support_agent.execute_action", span_type=SpanType.AGENT)
async def execute_action(ctx: TurnContext, *, pending: dict, consent: bool | None, conversation_id: str) -> dict:
    ctx.emit("agent_start", agent=AGENT, task=f"Execute remote action: {pending['action']}")
    if not guardrails.check_consent(ctx, consent, pending["action"]):
        ctx.emit("agent_end", agent=AGENT, summary="Action not executed (no consent)")
        return {"agent": AGENT, "status": "declined", "analysis": {"customer_explanation": "The customer did not authorise the remote reboot."}}
    reboot = await tools.call_tool(ctx, AGENT, "oss_remote_reboot_router",
                                   {"router_serial": pending["router_serial"], "conversation_id": conversation_id, "requested_by_agent": AGENT})
    status = await tools.call_tool(ctx, AGENT, "oss_get_router_status", {"customer_id": pending["customer_id"], "conversation_id": conversation_id})
    ok = status.get("wifi_led") == "green"
    ticket = await tools.call_tool(ctx, AGENT, "oss_open_tech_ticket", {
        "customer_id": pending["customer_id"], "router_serial": pending["router_serial"], "category": "WiFi",
        "description": f"{pending.get('diagnosis')} · {pending.get('root_cause')}", "actions_taken": f"Remote reboot {reboot.get('action_id')}",
        "status": "resolved" if ok else "escalated_l2", "priority": "medium", "conversation_id": conversation_id, "created_by_agent": AGENT})
    artifact = {"kind": "remote_action", "reboot": reboot, "router_after": {k: status.get(k) for k in ROUTER_FIELDS}, "ticket": ticket, "wifi_restored": ok}
    ctx.emit("action", agent=AGENT, action="oss_remote_reboot_router", result=reboot)
    ctx.emit("artifact", agent=AGENT, artifact=artifact)
    ctx.emit("agent_end", agent=AGENT, summary="WiFi restored" if ok else "Escalated to level 2")
    return {"agent": AGENT, "status": "ok" if ok else "escalated",
            "analysis": {"customer_explanation": ("Remote reboot completed: the WiFi radio is back on and devices are reconnecting. "
                                                  f"Ticket {ticket.get('ticket_id')} closed as resolved.") if ok else
                         f"The reboot did not restore WiFi; escalated with ticket {ticket.get('ticket_id')}."}}


def incident_start(router: dict) -> str | None:
    """UTC timestamp of the first WiFi failure event in the router's last 48 h ('2026-10-20T21:07:00…'), if any."""
    for e in router.get("events_48h") or []:
        if str(e.get("event", "")).startswith("WLAN_RADIO_INIT_FAILED"):
            return str(e.get("ts"))
    return None
