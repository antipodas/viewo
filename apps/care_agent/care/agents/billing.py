"""Billing AI Agent.

1. Agentic data gathering: the planner model selects BSS tools (MCP → Lakebase) to call, in parallel.
2. Deterministic completeness check: any missing evidence is fetched in code (the specialist never reasons with gaps).
3. Hyper-contextualised case file → routed by Unity AI Gateway to the model service for invoice reasoning.
4. Action: registers a billing claim for every wrong charge, under agent guardrails (evidence + €50 auto-approval limit).
"""
from __future__ import annotations

import asyncio
import json
import os

import mlflow
from mlflow.entities import SpanType

from .. import config, guardrails, llm, prompts, tools
from ..events import TurnContext
from .base import first, tool_loop

AGENT = "billing_agent"
# Reasoning budget for the invoice model (latency vs depth): VIEWO_BILLING_THINKING=off|adaptive|<tokens>.
_bt = os.getenv("VIEWO_BILLING_THINKING", "off")
BILLING_THINKING = False if _bt == "off" else True if _bt == "adaptive" else {"type": "enabled", "budget_tokens": int(_bt)}
TOOLS = ["bss_get_invoices", "bss_get_invoice_lines", "bss_get_call_detail_records", "bss_get_price_changes", "bss_get_tariff_plan"]


@mlflow.trace(name="billing_agent", span_type=SpanType.AGENT)
async def run(ctx: TurnContext, *, customer: dict, request: str, conversation_id: str) -> dict:
    cid = customer["customer_id"]
    ctx.emit("agent_start", agent=AGENT, task=request)
    system, pv = prompts.get("billing_planner")
    ctx.emit("prompt", agent=AGENT, prompt="billing_planner", version=pv)
    results = await tool_loop(ctx, agent=AGENT, system=system, tool_names=TOOLS, done=_evidence_complete,
                              user=f"Customer {cid} (plan {customer.get('plan_id')}). Request: {request}")

    # ---- deterministic completeness check
    invoices = (first(results, "bss_get_invoices") or {}).get("invoices") or []
    if len(invoices) < 2:
        invoices = (await tools.call_tool(ctx, AGENT, "bss_get_invoices", {"customer_id": cid, "last_n": 3}))["invoices"]
    latest, previous = invoices[0], invoices[1]
    have_lines = {r["args"].get("invoice_id") for r in results.get("bss_get_invoice_lines", [])}
    have_cdr = any(r["args"].get("billing_period") in (latest["billing_period"], None) for r in results.get("bss_get_call_detail_records", []))
    missing = [("bss_get_invoice_lines", {"invoice_id": i["invoice_id"]}) for i in (latest, previous) if i["invoice_id"] not in have_lines]
    if not have_cdr:
        missing.append(("bss_get_call_detail_records", {"customer_id": cid, "billing_period": latest["billing_period"]}))
    for t in ("bss_get_price_changes", "bss_get_tariff_plan"):
        if t not in results:
            missing.append((t, {"customer_id": cid}))
    ctx.emit("completeness_check", agent=AGENT, missing=[m[0] for m in missing])
    outs = await asyncio.gather(*(tools.call_tool(ctx, AGENT, n, a) for n, a in missing))
    for (n, a), o in zip(missing, outs):
        results.setdefault(n, []).append({"args": a, "result": o})

    lines = {i["invoice_id"]: (first(results, "bss_get_invoice_lines", invoice_id=i["invoice_id"]) or {}).get("lines", []) for i in (latest, previous)}
    cdr_res = next((r["result"] for r in results.get("bss_get_call_detail_records", [])
                    if r["result"].get("billing_period") == latest["billing_period"]), {})
    strip = ("citations", "pages", "pdf_path", "lakebase_ms")
    dossier = {
        "customer": {"customer_id": cid, "crm_name": customer.get("full_name"), "plan": customer.get("plan_name")},
        "invoices": [{k: v for k, v in i.items() if k not in strip} for i in invoices],
        "lines": lines,
        "charged_cdrs_latest_period": cdr_res.get("cdrs", []),
        "price_changes": (first(results, "bss_get_price_changes") or {}).get("price_changes", []),
        "tariff_plan": first(results, "bss_get_tariff_plan"),
    }

    # ---- hyper-contextualised case file → model routed by Unity AI Gateway
    spec, sv = prompts.get("billing_specialist")
    ctx.emit("routing", agent=AGENT, use_case="billing_invoice_comparison", model_service=config.MS["billing"],
             policy="accuracy > cost · multi-document numeric reasoning", prompt_version=sv,
             context_tokens_est=len(json.dumps(dossier, ensure_ascii=False, default=str)) // 4)
    res = await llm.chat(ctx, agent=AGENT, step_name="compare_invoices_detect_wrong_charges", service_key="billing",
                         messages=[{"role": "system", "content": spec},
                                   {"role": "user", "content": "CASE FILE:\n" + json.dumps(dossier, ensure_ascii=False, default=str)}],
                         max_tokens=8000, use_case="billing_invoice_comparison", thinking=BILLING_THINKING)
    analysis = res.json()
    ctx.emit("analysis", agent=AGENT, analysis=analysis, served_model=res.served_model)

    # ---- action: register claims for wrong charges (with guardrails)
    claims = []
    for wc in analysis.get("wrong_charges", []):
        if not guardrails.check_claim(ctx, wc)["allowed"]:
            continue
        claim = await tools.call_tool(ctx, AGENT, "bss_create_billing_claim", {
            "customer_id": cid, "invoice_id": wc.get("invoice_id") or latest["invoice_id"], "amount_eur": round(float(wc["amount_inc_vat_eur"]), 2),
            "reason": wc.get("reason", "Wrong charge"), "evidence": json.dumps(wc, ensure_ascii=False),
            "cdr_id": wc.get("cdr_id"), "conversation_id": conversation_id, "created_by_agent": AGENT})
        claims.append(claim)
    ctx.emit("action", agent=AGENT, action="bss_create_billing_claim", claims=claims)

    artifact = {
        "kind": "invoice_comparison",
        "latest": {k: v for k, v in latest.items() if k not in ("citations",)}, "previous": {k: v for k, v in previous.items() if k not in ("citations",)},
        "differences": analysis.get("differences", []), "wrong_charges": analysis.get("wrong_charges", []),
        "data_quality_alerts": analysis.get("data_quality_alerts", []), "claims": claims,
        "highlights": _highlights(latest, bool(analysis.get("wrong_charges"))),
    }
    ctx.emit("artifact", agent=AGENT, artifact=artifact)
    ctx.emit("agent_end", agent=AGENT, summary=analysis.get("summary"))
    return {"agent": AGENT, "status": "ok", "analysis": analysis, "claims": claims, "served_model": res.served_model}


def _evidence_complete(r: dict) -> bool:
    return all(k in r for k in TOOLS) and len(r.get("bss_get_invoice_lines", [])) >= 2


def _highlights(latest: dict, has_wrong: bool) -> list[dict]:
    """Bounding boxes (ai_extract citations) of the usage total and the out-of-bundle call inside the original PDF."""
    ev, cites, pages = latest.get("pdf_evidence") or {}, latest.get("citations") or [], latest.get("pages") or []
    if not (has_wrong and ev and cites and pages):
        return []
    by_id = {c.get("id"): c for c in cites}
    ids = [("Usage outside your bundle: +€0.55 (wrong charge)", (ev.get("citation_ids") or {}).get("usage_eur") or [])]
    ids += [("Wrongly charged call", c or []) for c in (ev.get("citation_ids") or {}).get("out_of_bundle_calls") or []]
    out = []
    for label, cid_list in ids:
        for cid in cid_list:
            for b in (by_id.get(cid) or {}).get("bbox", []):
                page = next((p for p in pages if p.get("id") == b.get("page_id")), {})
                out.append({"page": b.get("page_id"), "image_uri": page.get("image_uri"), "coord": b.get("coord"), "label": label})
    return out
