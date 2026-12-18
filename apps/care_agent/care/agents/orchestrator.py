"""AI Agents Orchestrator (LangGraph).

Graph per customer turn — deterministic and agentic steps combined:

    perceive ──► authenticate (deterministic) ──► discover_agents (Agent Registry) ──► dispatch (parallel A2A) ──► compose ──► END
        │                 └──────────────────────────────────────────────────────────────────────────────► compose
        ├──► execute_action (consented remote action) ─────────────────────────────────────────────────────► compose
        └──► compose (blocked by policy / small talk / closing)

Session state is a plain dataclass persisted to Lakebase after every turn (care/state.py), so a conversation survives
app restarts and can be served by any app instance.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

import mlflow
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from mlflow.entities import SpanType

from .. import guardrails, llm, prompts, registry, tools
from ..events import Step, TurnContext
from . import billing, tech_support

ACTIONABLE_DOMAINS = {"billing", "tech_support"}
INTENT_PHRASES = {
    "billing_query": "why your latest bill is higher", "billing_dispute": "the charges on your latest bill",
    "wifi_issue": "the problem with your WiFi", "fibre_outage": "your broadband connection", "tv_issue": "the problem with your TV",
}
AGENT_DOMAIN = {"billing_agent": "billing", "tech_support_agent": "tech_support"}
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
DNI_RE = re.compile(r"((?:\d[\s.-]*){8})-?\s*([A-Za-z])\b")  # speech-to-text writes "7 1 2 3 4 2 1 7 C"
INTENT_PHRASES_ES = {
    "billing_query": "por qué tu última factura es más alta", "billing_dispute": "los cargos de tu última factura",
    "wifi_issue": "el problema con tu WiFi", "fibre_outage": "tu conexión de banda ancha", "tv_issue": "el problema con tu TV",
}


@dataclass
class Session:
    session_id: str
    channel: str = "voice"
    caller_ani: str | None = None              # telephony metadata only: never used to identify or name the caller
    customer_hint: dict | None = None          # from the DNI lookup (identified, NOT verified)
    customer: dict | None = None               # full profile after verification
    verified: bool = False
    session_grant: str | None = None           # Lakebase row-level-security grant minted by the correct PIN (attached in code only)
    id_attempts: int = 0
    auth_attempts: int = 0
    messages: list[dict] = field(default_factory=list)
    pending_intents: list[dict] = field(default_factory=list)
    pending_action: dict | None = None
    held_results: list[dict] = field(default_factory=list)  # finished results kept until the customer answers the open question
    verified_announced: bool = False           # "you're verified" is said once per call (in the progressive message)
    retention_followup: dict | None = None     # loyalty callback booked by the retention rule (model-rated high churn risk)
    intents_seen: list[str] = field(default_factory=list)
    domains_seen: list[str] = field(default_factory=list)
    sentiments: list[str] = field(default_factory=list)
    agent_results: list[dict] = field(default_factory=list)
    refunded_eur: float = 0.0
    resolved: dict[str, bool] = field(default_factory=dict)
    turns: int = 0
    started_at: float = field(default_factory=time.time)
    cost_eur: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    steps: int = 0
    guardrail_triggers: int = 0
    truck_roll_avoided: bool = False
    trace_ids: list[str] = field(default_factory=list)
    language: str = "en"                       # last language detected by perception (spoken templates + spelled values)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, default=str)

    @classmethod
    def from_json(cls, raw: str | dict) -> "Session":
        d = json.loads(raw) if isinstance(raw, str) else raw
        return cls(**{f.name: d[f.name] for f in fields(cls) if f.name in d})


class GraphState(TypedDict, total=False):
    user_text: str
    blocked: dict | None
    perception: dict
    agents: list[dict]
    results: list[dict]
    interim: str | None
    answer: str
    answer_spoken: str | None                  # the turn's answer was already spoken progressively (turn-taking)


def _cfg(config: RunnableConfig) -> tuple[TurnContext, Session]:
    c = config["configurable"]
    return c["ctx"], c["session"]


# ------------------------------------------------------------------------------------ nodes
async def perceive(state: GraphState, config: RunnableConfig) -> GraphState:
    ctx, s = _cfg(config)
    system, pv = prompts.get("orchestrator_perceive")
    # The classifier never "takes part" in the conversation: it receives the transcript as data (otherwise it answers the customer).
    transcript = "\n".join(f"{'CUSTOMER' if m['role'] == 'user' else 'ASSISTANT'}: {m['content']}" for m in s.messages[-7:-1])
    pending = f"\nPROPOSED ACTION AWAITING CONSENT: {s.pending_action['action']}" if s.pending_action else ""
    convo = [{"role": "user", "content": f"PREVIOUS TRANSCRIPT:\n{transcript or '(start of the call)'}{pending}\n\n"
                                         f"LAST CUSTOMER MESSAGE TO ANALYSE:\n{state['user_text']}\n\nReturn only the JSON."}]
    res = await llm.chat(ctx, agent="orchestrator", step_name="detect_intent_sentiment", service_key="intent",
                         messages=[{"role": "system", "content": system}, *convo], max_tokens=400, use_case="intent_sentiment_detection")
    if res.policy:  # a Unity AI Gateway service policy blocked the customer message
        ctx.emit("perception", intents=[{"intent": "blocked_by_policy", "summary": "Message blocked by a gateway guardrail"}],
                 sentiment={"label": "neutral", "score": 0}, pin_detected=False, consent=None, prompt_version=pv)
        return {"perception": {"intents": [], "sentiment": {"label": "neutral"}, "national_id": None, "security_pin": None, "consent": None}, "blocked": res.policy}
    try:
        p = res.json()
    except Exception as e:
        ctx.emit("warning", detail=f"perception parse error: {e}; raw={res.text[:300]!r} → retry")
        try:
            res = await llm.chat(ctx, agent="orchestrator", step_name="detect_intent_sentiment_retry", service_key="intent",
                                 messages=[{"role": "system", "content": system + "\nAnswer ONLY with the JSON object, no extra text."}, *convo],
                                 max_tokens=400, use_case="intent_sentiment_detection")
            p = res.json()
        except Exception:
            p = None
    if not p:
        p = {"intents": [{"intent": "other", "summary": state["user_text"]}], "sentiment": {"label": "neutral", "score": 0}, "security_pin": None, "consent": None}
    for it in p.get("intents", []):
        it["domain"] = registry.domain_for_intent(it.get("intent"))
    p["national_id"] = national_id_from(p.get("national_id"), state["user_text"])
    s.sentiments.append(p.get("sentiment", {}).get("label", "neutral"))
    if p.get("language") in ("en", "es"):
        s.language = p["language"]
    ctx.emit("perception", intents=p.get("intents", []), sentiment=p.get("sentiment"), national_id_detected=bool(p.get("national_id")),
             pin_detected=bool(p.get("security_pin")), consent=p.get("consent"), language=p.get("language"), prompt_version=pv)
    return {"perception": p}


def route_after_perceive(state: GraphState, config: RunnableConfig) -> str:
    _, s = _cfg(config)
    p = state["perception"]
    held = {AGENT_DOMAIN.get(r.get("agent")) for r in s.held_results}
    actionable = [i for i in p.get("intents", []) if i.get("domain") in ACTIONABLE_DOMAINS - held]  # a held result is told, not recomputed
    if actionable:
        s.pending_intents = _merge_intents(s.pending_intents, actionable)
    if state.get("blocked"):
        return "compose"
    if not s.verified:
        # Identity is checked when the customer asks for something on their account (or gives their DNI / PIN) — an off-topic
        # message gets a polite redirect, not an identity request.
        return "authenticate" if (s.pending_intents or p.get("national_id") or p.get("security_pin")) else "compose"
    if s.pending_action and p.get("consent") is not None:
        return "execute_action"
    if s.pending_intents:
        return "discover_agents"
    return "compose"


async def authenticate(state: GraphState, config: RunnableConfig) -> GraphState:
    """Deterministic identity flow in two steps, no LLM decides: (1) identify the caller by their DNI (hash lookup in CRM —
    no name is used before this), (2) verify them with the security PIN (hash compare)."""
    ctx, s = _cfg(config)
    ctx.emit("node", node="authenticate", detail="Deterministic identity verification flow")
    p = state["perception"]
    if not identified(s):
        if not p.get("national_id"):
            ctx.emit("auth", status="id_requested")
            return {"interim": None}
        s.id_attempts += 1
        s.customer_hint = await tools.call_tool(ctx, "orchestrator", "crm_identify_by_national_id", {"national_id": p["national_id"]})
        ctx.add_step(Step("orchestrator", "auth", "identify_by_national_id", latency_ms=1, status="ok" if identified(s) else "failed"))
        if not identified(s):
            ctx.emit("auth", status="id_not_found", attempts=s.id_attempts)
            return {"interim": None}
    pin = p.get("security_pin")
    if not pin:
        ctx.emit("auth", status="pin_requested", identified_by="national_id")
        return {"interim": None}
    s.auth_attempts += 1
    cid = (s.customer_hint or {}).get("customer_id")
    v = (await tools.call_tool(ctx, "orchestrator", "crm_verify_identity", {"customer_id": cid, "security_pin": str(pin),
                                                                          "conversation_id": s.session_id}) if cid else {"verified": False})
    s.verified = bool(v.get("verified"))
    s.session_grant = ctx.session_grant if s.verified else None
    ctx.add_step(Step("orchestrator", "auth", "verify_security_pin", latency_ms=1, status="ok" if s.verified else "failed"))
    ctx.emit("auth", status="verified" if s.verified else "failed", attempts=s.auth_attempts)
    if s.verified:
        s.customer = await tools.call_tool(ctx, "orchestrator", "crm_get_customer_profile", {"customer_id": cid})
        ctx.emit("customer", customer=_public_profile(s.customer))
    return {}


def route_after_auth(state: GraphState, config: RunnableConfig) -> str:
    _, s = _cfg(config)
    return "discover_agents" if s.verified and s.pending_intents else "compose"


async def discover_agents(state: GraphState, config: RunnableConfig) -> GraphState:
    ctx, s = _cfg(config)
    with mlflow.start_span(name="orchestrator.agent_registry.discover", span_type=SpanType.RETRIEVER) as span:
        agents = registry.discover([i["intent"] for i in s.pending_intents])
        span.set_inputs({"intents": [i["intent"] for i in s.pending_intents]})
        span.set_outputs([a["agent_id"] for a in agents])
    ctx.add_step(Step("orchestrator", "registry", "agent_registry.discover", latency_ms=8))
    ctx.emit("discovery", agents=[{"agent_id": a["agent_id"], "name": a["name"], "version": a["version"], "skills": a["skills"],
                                   "specialist_model_service": a["specialist_model_service"]} for a in agents])
    return {"agents": agents}


async def dispatch(state: GraphState, config: RunnableConfig) -> GraphState:
    ctx, s = _cfg(config)
    name = (s.customer or {}).get("full_name", "").split(" ")[0]
    interim = interim_message(name, [i["intent"] for i in s.pending_intents], s.language)
    ctx.emit("assistant_interim", text=interim)
    s.verified_announced = True
    runners = {"billing_agent": billing.run, "tech_support_agent": tech_support.run}
    by_agent: dict[str, list[str]] = {}
    for it in s.pending_intents:
        for a in state.get("agents", []):
            if it["intent"] in a["handles_intents"]:
                by_agent.setdefault(a["agent_id"], []).append(it.get("summary") or it["intent"])
    ctx.emit("a2a", protocol="A2A-style task delegation", tasks=[{"agent": a, "request": r} for a, r in by_agent.items()])
    tasks = [asyncio.create_task(runners[a](ctx, customer=s.customer, request="; ".join(reqs), conversation_id=s.session_id))
             for a, reqs in by_agent.items() if a in runners]
    clean, spoken, held, asked = [], [interim], [], None
    for i, fut in enumerate(asyncio.as_completed(tasks)):
        try:
            r = await fut
        except Exception as e:
            ctx.emit("agent_error", error=str(e)[:300])
            r = {"agent": "unknown", "status": "error", "analysis": {"customer_explanation": "I couldn't complete this part right now."}}
        clean.append(r)
        if r.get("pending_action"):
            s.pending_action = r["pending_action"]
        for c in r.get("claims") or []:
            if not c.get("already_registered"):  # a claim returned from an earlier call is not refunded (or counted) again
                s.refunded_eur += float(c.get("amount_eur") or 0)
        if r.get("status") == "ok":
            s.resolved[r["agent"]] = True
        if asked:  # turn-taking: a question is open, so the other results wait for the customer's answer
            held.append(r)
        elif i == 0 and len(tasks) > 1 and r.get("pending_action"):
            # The first finished result ends with a question (consent for a remote action): ask it now, and tell the other
            # topics only after the customer has answered — one question at a time.
            asked = await _compose(ctx, s, state, [r], spoken, mode="ask_first")
            ctx.emit("assistant_interim", text=asked, partial=True)
        elif i == 0 and len(tasks) > 1:
            # Progressive response: speak the first finished result while the other agents keep working.
            partial = await _compose(ctx, s, state, [r], spoken, mode="partial")
            ctx.emit("assistant_interim", text=partial, partial=True)
            spoken.append(partial)
    s.domains_seen = list(dict.fromkeys(s.domains_seen + [i["domain"] for i in s.pending_intents]))
    s.intents_seen = list(dict.fromkeys(s.intents_seen + [i["intent"] for i in s.pending_intents]))
    s.pending_intents = []
    s.agent_results.extend(clean)
    if asked:
        s.held_results = held
        return {"results": [], "interim": " ".join(spoken), "answer_spoken": asked}
    return {"results": clean[1:] if len(clean) > 1 else clean, "interim": " ".join(spoken)}


async def execute_action(state: GraphState, config: RunnableConfig) -> GraphState:
    ctx, s = _cfg(config)
    pending, s.pending_action = s.pending_action, None
    r = await tech_support.execute_action(ctx, pending=pending, consent=state["perception"].get("consent"), conversation_id=s.session_id)
    s.truck_roll_avoided = s.truck_roll_avoided or r.get("status") == "ok"
    s.agent_results.append(r)
    return {"results": [r]}


SAFE_REPLY = "Sorry, I can't help with that. I can help you with your bills, your broadband, your router or any Viewo service. What do you need?"
COMPOSE_BLOCKED_REPLY = "Sorry, I didn't quite get that. Could you tell me again how I can help with your bill, your broadband or your router?"


async def compose(state: GraphState, config: RunnableConfig) -> GraphState:
    ctx, s = _cfg(config)
    if state.get("blocked"):
        b = state["blocked"] or {}
        ctx.emit("guardrail", agent="orchestrator", layer="Orchestrator · safe reply after DENY", decision="DENY",
                 detail={"policy": b.get("policy_name") or b.get("name") or "service_policy"})
        return {"answer": SAFE_REPLY}
    if state.get("answer_spoken"):
        return {"answer": state["answer_spoken"]}
    results, mode = state.get("results", []), None
    if s.held_results and s.verified:  # the customer answered the open question: now tell what was kept for after it
        results, s.held_results, mode = results + s.held_results, [], "follow_up"
    answer = await _compose(ctx, s, state, results, [state["interim"]] if state.get("interim") else [], mode=mode)
    return {"answer": answer}


async def _compose(ctx: TurnContext, s: Session, state: GraphState, results: list[dict], already_said: list[str], mode: str | None = None) -> str:
    """mode: None (final reply) · "partial" (first of several results, no question yet) · "ask_first" (first result ends with a
    question; the other topics wait for the answer) · "follow_up" (answer handled, then the results that were waiting)."""
    system, pv = prompts.get("orchestrator_compose")
    p = state.get("perception", {})
    context = {
        "customer": _public_profile(s.customer) if s.customer else
                    {"first_name": s.customer_hint["first_name"] if identified(s) else None, "identified": identified(s), "verified": False},
        "verified": s.verified,
        "current_sentiment": p.get("sentiment"),
        "language": p.get("language", "en"),
        "turn_intents": p.get("intents"),
        "pending_verification": [i.get("summary") for i in s.pending_intents] if not s.verified else [],
        "agent_results": [{"agent": r.get("agent"), "status": r.get("status"), "result": _agent_brief(r, s.language)} for r in results],
        "action_awaiting_consent": s.pending_action and {"action": s.pending_action["action"]},
        "already_said_this_turn": already_said,
    }
    if mode == "partial":
        context["action_awaiting_consent"] = None  # consent is asked once, in the final reply, after both results
        context["instruction"] = ("PARTIAL reply: communicate only this result (≤ 60 words) and say you'll tell them about the other topic you are "
                                  "still checking in a moment. If there is an action needing consent, do NOT ask for it yet.")
    elif mode == "ask_first":
        context["topics_after_the_answer"] = [i.get("summary") or i["intent"] for i in s.pending_intents
                                              if i.get("domain") != AGENT_DOMAIN.get(results[0].get("agent"))]
        context["instruction"] = ("Communicate only this result (≤ 70 words), without greeting or thanking again. Then say in a few words that "
                                  "you'll go through topics_after_the_answer once they have answered. The VERY LAST sentence must be one explicit "
                                  "yes/no question — do they want you to do the pending action now? — with nothing after it.")
    elif mode == "follow_up":
        context["instruction"] = ("First, in one or two sentences, tell the outcome of what the customer just answered (the action done, or "
                                  "declined). Then say \"Now, about …\" and explain the other result(s), which were kept until they answered. "
                                  "No greeting.")
    elif already_said:
        context["instruction"] = ("Continue the conversation without greeting or thanking again and without repeating what was said; tell only what is new."
                                  + (" End by asking whether they want you to do the pending action now (yes/no)." if s.pending_action else ""))
    if not s.verified and (s.pending_intents or identified(s) or p.get("national_id") or p.get("security_pin")):
        if not identified(s):
            context["instruction"] = (
                "Identity check, step 1 of 2 (security policy): you do NOT know who the caller is yet, so do not use or guess any name. "
                "Summarise in one sentence what you understood and ask for their DNI, their national ID number (8 digits and a letter)."
                if s.id_attempts == 0 else
                "The DNI given does not match any customer: without using any name, kindly ask them to repeat it slowly, digits and letter.")
        elif s.auth_attempts == 0:
            context["instruction"] = ("Identity check, step 2 of 2: the DNI matched. Greet the customer by their first name, say you have found "
                                      "their account and ask for their 4-digit security PIN. Do not share any account detail yet.")
        else:
            context["instruction"] = "The PIN does not match: kindly ask them to repeat it."
    elif not s.verified:
        context["instruction"] = ("Nothing on the customer's account was requested: do NOT ask for the PIN. Politely say what you can help with "
                                  "(bills, broadband, WiFi, TV, mobile) and ask how you can help.")
    # Instructions go in the system message and the last message carries DATA only: imperative instructions sent in a "user"
    # turn ("do not read it out", "ask for their PIN") look like a prompt injection to the gateway Jailbreak guardrail
    # (measured: 2 of 7 legitimate scenarios blocked). The data message must stay last — with the history ending on the
    # customer's turn the model just repeated the interim reply.
    instruction = context.pop("instruction", None)
    if s.verified_announced:
        instruction = ((instruction + " ") if instruction else "") + (
            "The customer has already been told they are verified: never mention verification, their identity or the PIN again, "
            "and don't thank them for it.")
    if any(c.get("already_registered") for r in results for c in (r.get("claims") or [])):
        instruction = ((instruction + " ") if instruction else "") + (
            "A claim for this charge was ALREADY registered on an earlier call (already_registered_on_an_earlier_call): say it is already "
            "being credited with that reference — do not say a new refund was made.")
    task = ("\n\nYou will receive the case data for this reply as JSON in the last message (never read it out). "
            "Field already_said_this_turn lists what you have ALREADY said in this turn: never repeat or re-greet, continue with what is new.")
    if instruction:
        task += "\nMANDATORY FOR THIS REPLY (overrides the general rules above): " + instruction
    res = await llm.chat(ctx, agent="orchestrator", step_name="compose_partial_reply" if mode in ("partial", "ask_first") else "compose_personalised_reply",
                         service_key="orchestrator",
                         messages=[{"role": "system", "content": system + task}, *s.messages[-6:],
                                   {"role": "user", "content": "Case data (JSON): " + json.dumps(context, ensure_ascii=False, default=str)}],
                         max_tokens=500, use_case="response_composition")
    ctx.emit("prompt", agent="orchestrator", prompt="orchestrator_compose", version=pv)
    if res.policy:  # never speak the gateway's internal block message to the customer
        ctx.emit("guardrail", agent="orchestrator", layer="Orchestrator · safe reply after DENY", decision="DENY",
                 detail={"policy": res.policy.get("name") or "service_policy", "step": "compose"})
        return COMPOSE_BLOCKED_REPLY
    return guardrails.mask_pii(ctx, res.text.strip())


# ------------------------------------------------------------------------------------ graph
def build_graph():
    g = StateGraph(GraphState)
    for name, fn in [("perceive", perceive), ("authenticate", authenticate), ("discover_agents", discover_agents),
                     ("dispatch", dispatch), ("execute_action", execute_action), ("compose", compose)]:
        g.add_node(name, fn)
    g.set_entry_point("perceive")
    g.add_conditional_edges("perceive", route_after_perceive, ["authenticate", "execute_action", "discover_agents", "compose"])
    g.add_conditional_edges("authenticate", route_after_auth, ["discover_agents", "compose"])
    g.add_edge("discover_agents", "dispatch")
    g.add_edge("dispatch", "compose")
    g.add_edge("execute_action", "compose")
    g.add_edge("compose", END)
    return g.compile()


GRAPH = build_graph()


async def run_turn(ctx: TurnContext, s: Session, user_text: str) -> str:
    # Root span with MINIMAL inputs (session id, turn, utterance): the session object (history, profile) must not be copied
    # into every trace — found when the evaluation judges were scoring the whole serialized session instead of the turn.
    with mlflow.start_span(name="orchestrator.turn", span_type=SpanType.AGENT) as root:
        s.turns += 1
        root.set_inputs({"session_id": s.session_id, "turn": s.turns, "user_text": user_text})
        s.messages.append({"role": "user", "content": user_text})
        mlflow.update_current_trace(
            metadata={"mlflow.trace.session": s.session_id, "mlflow.trace.user": (s.customer_hint or {}).get("customer_id", "anon")},
            tags={"channel": s.channel, "app": "viewo-care-agent", "turn": str(s.turns)})
        ctx.emit("turn_start", session_id=s.session_id, turn=s.turns, user_text=user_text)
        ctx.session_grant = s.session_grant
        out = await GRAPH.ainvoke({"user_text": user_text}, config={"configurable": {"ctx": ctx, "session": s}})
        answer = out.get("answer") or "Sorry, could you say that again?"
        root.set_outputs(answer)
        trace_id = root.trace_id
    s.messages.append({"role": "assistant", "content": answer})
    s.cost_eur += ctx.cost
    s.tokens_in += sum(x.input_tokens for x in ctx.steps)
    s.tokens_out += sum(x.output_tokens for x in ctx.steps)
    s.steps += len(ctx.steps)
    s.guardrail_triggers += sum(1 for x in ctx.steps if (x.step_type == "guardrail" and x.status != "ok") or x.step_name == "mask_pii_output")
    if trace_id:
        s.trace_ids.append(trace_id)
    await retention_rule(ctx, s)
    # already_spoken: the answer went out progressively (an open question while other results wait) — the UI must not repeat it.
    ctx.emit("assistant_message", text=answer, trace_id=trace_id, already_spoken=bool(out.get("answer_spoken")))
    ctx.emit("turn_end", latency_ms=int((time.time() - ctx.t0) * 1000), ttft_ms=ctx.first_token_ms, cost_eur=round(ctx.cost, 6),
             tokens=ctx.tokens, steps=len(ctx.steps),
             session_totals={"cost_eur": round(s.cost_eur, 5), "tokens": s.tokens_in + s.tokens_out, "turns": s.turns, "refunded_eur": round(s.refunded_eur, 2)})
    return answer


# ------------------------------------------------------------------------------------ helpers
async def retention_rule(ctx: TurnContext, s: Session) -> None:
    """Deterministic retention policy on the churn model's prediction (UC champion of viewo_care.ai.churn_propensity): a verified
    caller rated HIGH risk who hit a service failure in this call (a wrong charge refunded or a fault fixed) gets a loyalty-team
    callback. Never said to the customer and never decided by an LLM; booked once per call."""
    c = s.customer or {}
    failure = s.refunded_eur > 0 or s.truck_roll_avoided
    if not s.verified or s.retention_followup or not failure or c.get("churn_risk") is None:
        return
    decision = {"churn_risk": c["churn_risk"], "band": c.get("churn_risk_band"), "model_version": c.get("churn_model_version"),
                "drivers": c.get("churn_drivers"), "service_failure": True}
    if c.get("churn_risk_band") != "high":
        ctx.emit("guardrail", layer="Agent · retention policy (churn model)", decision="NO_ACTION", detail=decision)
        s.retention_followup = {"booked": False, **decision}
        return
    out = await tools.call_tool(ctx, "orchestrator", "crm_create_retention_followup", {
        "customer_id": c["customer_id"], "churn_risk": c["churn_risk"], "model_version": str(c.get("churn_model_version")),
        "drivers": c.get("churn_drivers") or [], "conversation_id": s.session_id,
        "reason": f"High churn risk ({c['churn_risk']:.0%}) after a service failure in this call (refund €{s.refunded_eur:.2f}, "
                  f"engineer visit avoided: {'yes' if s.truck_roll_avoided else 'no'})"})
    s.retention_followup = {"booked": True, **decision, **(out if isinstance(out, dict) else {})}
    ctx.emit("guardrail", layer="Agent · retention policy (churn model)", decision="ALLOW", detail=decision)
    ctx.emit("action", action="crm_create_retention_followup", result=out)


def identified(s: Session) -> bool:
    """Step 1 of the identity flow passed: the DNI matched a customer (not verified until the PIN matches)."""
    return isinstance(s.customer_hint, dict) and bool(s.customer_hint.get("found"))


def national_id_from(perceived: str | None, text: str) -> str | None:
    """The DNI the customer gave this turn, in canonical form (8 digits + control letter). Prefers the first candidate whose
    checksum is valid (perception's value, then a regex over the transcript); an invalid one is still returned so the CRM
    lookup fails and the customer is asked to repeat it — never silently ignored."""
    cands = [perceived or ""] + ["".join(m) for m in DNI_RE.findall(text)]
    cands = ["".join(ch for ch in str(c) if ch.isalnum()).upper() for c in cands]
    cands = [c for c in cands if c]
    for c in cands:
        if len(c) == 9 and c[:8].isdigit() and DNI_LETTERS[int(c[:8]) % 23] == c[8]:
            return c
    return cands[0] if cands else None


def _merge_intents(old: list[dict], new: list[dict]) -> list[dict]:
    seen = {i["intent"] for i in old}
    return old + [i for i in new if i["intent"] not in seen]


def _public_profile(c: dict | None) -> dict:
    if not c:
        return {}
    return {k: c.get(k) for k in ("customer_id", "full_name", "segment", "value_tier", "tenure_months", "plan_id", "plan_name", "city",
                                  "eircode", "nps_last", "churn_risk", "churn_risk_band", "churn_drivers", "churn_model_version", "preferred_channel", "iban_masked", "bank_name", "router_serial",
                                  "router_model")} | {"products": [p.get("product") for p in c.get("products", [])], "lines": c.get("line_count")}


def _agent_brief(r: dict, lang: str = "en") -> Any:
    a = r.get("analysis") or {}
    brief = {k: a.get(k) for k in ("summary", "comparison", "customer_explanation", "diagnosis", "root_cause", "recommended_action", "since") if a.get(k)}
    if brief.get("since") and (spoken := spell_since(str(brief["since"]), lang)):
        brief["since_spoken"] = spoken  # the model once turned 21:07 UTC into "nine past nine"
        brief.pop("since")
    if isinstance(a.get("comparison"), dict):
        c = a["comparison"]
        brief["comparison"] = {**c, **{f"{k}_spoken": spell_eur(c[k], lang) for k in ("latest_total_eur", "previous_total_eur", "difference_eur")
                                       if isinstance(c.get(k), (int, float))}}
    if a.get("differences"):
        # Amounts are spelled out here too: the model once said "one euro ninety-nine each" for two +€0.99 changes.
        brief["differences"] = [{**{k: d.get(k) for k in ("concept", "amount_eur_inc_vat", "category", "legitimate")},
                                 "amount_spoken": spell_eur(d.get("amount_eur_inc_vat"), lang)} for d in a["differences"]]
    if r.get("claims"):
        # The spoken reference is computed here: left to the model it copied the prompt's example instead of the real id.
        brief["claims"] = [{"amount": c.get("amount_eur"), "status": c.get("status"), "refund": c.get("refund_channel"),
                            "already_registered_on_an_earlier_call": bool(c.get("already_registered")),
                            "reference_last4_spoken": spell_reference(c.get("claim_id") or "", lang)} for c in r["claims"]]
    return brief


# Spoken values are computed in code, in the customer's language: left to the model, a claim reference was copied from the
# prompt's example, an amount was misread ("one euro ninety-nine each") and a Spanish reply spelled digits in Russian and English.
_DIGITS = {"en": "zero one two three four five six seven eight nine".split(), "es": "cero uno dos tres cuatro cinco seis siete ocho nueve".split()}
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_ES_UNITS = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho "
             "diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
_ES_TENS = "_ _ veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
_DUBLIN = ZoneInfo("Europe/Dublin")
_ES_MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
_ES_HUNDREDS = "_ ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()


def _words(n: int, lang: str = "en") -> str:
    if lang == "es":
        if n < 30:
            return _ES_UNITS[n]
        if n < 100:
            return _ES_TENS[n // 10] + (" y " + _ES_UNITS[n % 10] if n % 10 else "")
        if n < 1000:
            return "cien" if n == 100 else _ES_HUNDREDS[n // 100] + (" " + _words(n % 100, lang) if n % 100 else "")
        return str(n)
    if n < 20:
        return _UNITS[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _UNITS[n % 10] if n % 10 else "")
    if n < 1000:
        return _UNITS[n // 100] + " hundred" + (" and " + _words(n % 100) if n % 100 else "")
    return str(n)


def _apocope(words: str) -> str:
    """Before a noun: 'uno' → 'un', 'veintiuno' → 'veintiún' ('veintiún euros', 'un céntimo')."""
    if words.endswith("veintiuno"):
        return words[:-len("veintiuno")] + "veintiún"
    return words[:-1] if words.endswith("uno") else words


def spell_eur(amount: Any, lang: str = "en") -> str | None:
    """107.52 → 'one hundred and seven euro fifty-two' / 'ciento siete euros con cincuenta y dos céntimos'; 0.99 → 'ninety-nine cents'."""
    try:
        cents = round(abs(float(amount)) * 100)
    except (TypeError, ValueError):
        return None
    euro, cent = divmod(cents, 100)
    if lang == "es":
        e = f"{_apocope(_words(euro, 'es'))} euro{'s' if euro != 1 else ''}"
        c = f"{_apocope(_words(cent, 'es'))} céntimo{'s' if cent != 1 else ''}"
        return c if euro == 0 else e + (f" con {c}" if cent else "")
    if euro == 0:
        return f"{_words(cent)} cent{'s' if cent != 1 else ''}"
    return f"{_words(euro)} euro" + (f" {_words(cent)}" if cent else "")


def spell_reference(ref: str, lang: str = "en") -> str:
    """'CLM-AC76A44E' → 'A-four-four-E' / 'A-cuatro-cuatro-E' (last 4 characters, voice-friendly)."""
    digits = _DIGITS.get(lang, _DIGITS["en"])
    return "-".join(digits[int(ch)] if ch.isdigit() else ch.upper() for ch in ref[-4:])


def spell_since(text: str, lang: str = "en", now: datetime | None = None) -> str | None:
    """'2026-10-19 21:07 UTC …' → 'last night at 10:07 pm' / 'anoche a las 22:07' (Irish local time, relative day)."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})", text)
    if not m:
        return None
    ts = datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}:{m.group(3)}:00+00:00").astimezone(_DUBLIN)
    today = (now or datetime.now(timezone.utc)).astimezone(_DUBLIN).date()
    days = (today - ts.date()).days
    evening = ts.hour >= 18
    if lang == "es":
        day = "hoy" if days == 0 else ("anoche" if evening else "ayer") if days == 1 else f"el {ts.day} de {_ES_MONTHS[ts.month - 1]}"
        return f"{day} a las {ts:%H:%M}"
    day = "today" if days == 0 else ("last night" if evening else "yesterday") if days == 1 else f"on {ts:%d %B}".replace(" 0", " ")
    return f"{day} at {ts.hour % 12 or 12}:{ts:%M} {'pm' if ts.hour >= 12 else 'am'}"


def interim_message(first_name: str, intents: list[str], lang: str = "en") -> str:
    """What the customer hears while the agents work — a template, in their language."""
    phrases = [p for p in ((INTENT_PHRASES_ES if lang == "es" else INTENT_PHRASES).get(i) for i in intents) if p]
    if lang == "es":
        if len(phrases) > 1:
            return f"Gracias, {first_name}, identidad verificada. Dame unos segundos: estoy revisando a la vez {' y '.join(phrases)}."
        return f"Gracias, {first_name}. Dame unos segundos mientras lo reviso."
    if len(phrases) > 1:
        return f"Thanks {first_name}, you're verified. Give me a few seconds — I'm checking {' and '.join(phrases)} at the same time."
    return f"Thanks {first_name}. Give me a few seconds while I check that."
