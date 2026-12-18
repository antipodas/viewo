"""LLM access through Unity AI Gateway model services (OpenAI-compatible unified API).

Agents never call a concrete model: they call a governed *model service* (UC securable).
The gateway applies routing (traffic split + fallbacks), rate limits, service policies
(guardrails) and inference logging. This module records which model actually served each
call, tokens, latency and estimated cost, and surfaces guardrail decisions.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import mlflow
from mlflow.entities import SpanType
from openai import AsyncOpenAI, BadRequestError

from . import config
from .events import Step, TurnContext
from .workspace import gateway_token, workspace_host

_client: AsyncOpenAI | None = None
PRICES: dict[str, tuple[float, float]] = dict(config.DEFAULT_PRICES)
# model service (catalog.schema.name) → primary destinations [(model, traffic %)], read from the gateway at startup (registry.load)
ROUTES: dict[str, list[tuple[str, int]]] = {}


def client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=gateway_token(), base_url=f"{workspace_host()}/ai-gateway/mlflow/v1", timeout=90, max_retries=1)
    _client.api_key = gateway_token()  # SDK caches/refreshes OAuth tokens
    return _client


def canonical_model(served: str | None) -> str | None:
    """'eu.anthropic.claude-opus-5-5' / 'databricks-claude-opus-5-5' → 'claude-opus-5-5'."""
    if not served:
        return None
    s = served.split("/")[-1].lower().replace("databricks-", "")
    s = re.sub(r"^(eu|us|global|apac)\.", "", s)
    s = re.sub(r"^(anthropic|meta|openai|google)\.", "", s)
    s = re.sub(r"-\d{8}-v\d+:\d+$", "", s)
    for known in sorted(PRICES, key=len, reverse=True):
        if known in s:
            return known
    return s


def estimate_cost(model: str | None, tin: int, tout: int) -> float:
    pin, pout = PRICES.get(model or "", (1.0, 5.0))
    return tin / 1e6 * pin + tout / 1e6 * pout


def resolve_served(reported: str | None, service: str, tin: int, tout: int) -> tuple[str | None, float]:
    """(served model, estimated cost). Uses the response's `model` when it names a destination. Some workspaces echo the
    model service name instead (no destination in the body or headers) → fall back to the service's routing: one destination
    → that model; an A/B split → 'model_a|model_b' and the traffic-weighted cost, because the response does not say which
    side served. A fallback destination serving the call is not visible in that case (lesson #66)."""
    served = canonical_model(reported)
    if served in PRICES:
        return served, estimate_cost(served, tin, tout)
    dests = ROUTES.get(service) or []
    if len(dests) == 1:
        return dests[0][0], estimate_cost(dests[0][0], tin, tout)
    if dests:
        total = sum(p for _, p in dests) or 1
        return "|".join(m for m, _ in dests), sum(estimate_cost(m, tin, tout) * p / total for m, p in dests)
    return served, estimate_cost(served, tin, tout)


@dataclass
class LLMResult:
    text: str
    tool_calls: list[dict] = field(default_factory=list)
    model_service: str = ""
    served_model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_eur: float = 0.0
    policy: dict | None = None
    raw_message: dict | None = None

    def json(self) -> Any:
        return parse_json(self.text)


def _content_text(content: Any) -> str:
    """Claude Opus may return content as a list of blocks (reasoning + text)."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in (None, "text", "output_text"))
    return str(content)


def parse_json(text: str) -> Any:
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError(f"No JSON in model output: {text[:200]}")
    depth, end, opener = 0, None, text[start]
    closer = "}" if opener == "{" else "]"
    in_str = esc = False
    for i, ch in enumerate(text[start:], start):
        if in_str:
            esc = (ch == "\\") and not esc
            if ch == '"' and not esc:
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    return json.loads(text[start:end])


# "Thinking off" as the service's PRIMARY model expects it: Sonnet/Opus 5.5 accept only "between_tools", Haiku 5.5 "disabled".
# Found in the gateway inference tables (evidence/history/run_2026-10-21): starting every call with "disabled" made each billing call
# fail once with HTTP 400 and retry; now only challenger traffic (open-weights models reject the field) takes the retry below.
THINKING_OFF = {"billing": {"type": "between_tools"}}


async def chat(ctx: TurnContext, *, agent: str, step_name: str, service_key: str, messages: list[dict],
               tools: list[dict] | None = None, max_tokens: int = 1200, temperature: float | None = None,
               use_case: str | None = None, thinking: bool | dict = False) -> LLMResult:
    service = config.MS[service_key]
    ctx.emit("llm_start", agent=agent, step=step_name, model_service=service, use_case=use_case)
    t0 = time.time()
    kwargs: dict[str, Any] = dict(model=service, messages=messages, max_tokens=max_tokens)
    # Request tags → service policies (registered-agent check) + cost attribution in system.ai_gateway.usage
    kwargs["extra_headers"] = {"Databricks-Ai-Gateway-Request-Tags": json.dumps(
        {"agent": agent, "use_case": use_case or step_name, "session": ctx.session_id, "app": "viewo-care-agent"})}
    if temperature is not None:  # several frontier models (e.g. Claude Haiku/Opus 5.5) reject sampling params
        kwargs["temperature"] = temperature
    if tools:
        kwargs["tools"] = tools
    # Claude 5.x uses adaptive thinking by default. False → disabled (latency-critical steps),
    # True → adaptive (model decides), dict → explicit config, e.g. {"type": "enabled", "budget_tokens": 2048}.
    if thinking is False:
        kwargs["extra_body"] = {"thinking": THINKING_OFF.get(service_key, {"type": "disabled"})}
    elif isinstance(thinking, dict):
        kwargs["extra_body"] = {"thinking": thinking}
    with mlflow.start_span(name=f"{agent}.{step_name}", span_type=SpanType.CHAT_MODEL) as span:
        span.set_inputs({"model_service": service, "messages": messages[-6:], "tools": [t["function"]["name"] for t in tools or []]})
        status = "ok"
        try:
            # Model-specific thinking contract: Sonnet/Opus 5.5 only accept "between_tools" to turn thinking off, open-weights
            # models reject the field. With A/B routing each retry may land on a different destination → adapt up to 3 times.
            for attempt in range(3):
                try:
                    raw = await client().chat.completions.with_raw_response.create(**kwargs)
                    break
                except BadRequestError as e:
                    if attempt == 2 or "extra_body" not in kwargs or "thinking" not in str(e):
                        raise
                    if "between_tools" in str(e) and kwargs["extra_body"]["thinking"].get("type") != "between_tools":
                        kwargs["extra_body"] = {"thinking": {"type": "between_tools"}}
                    else:
                        kwargs.pop("extra_body")
            body = raw.http_response.json()
        except Exception as e:  # rate limit (429) after gateway fallbacks, timeouts…
            status = "error"
            ctx.add_step(Step(agent, "llm", step_name, service, None, 0, 0, int((time.time() - t0) * 1000), 0.0, "error"))
            ctx.emit("llm_error", agent=agent, step=step_name, model_service=service, error=str(e)[:300])
            span.set_attribute("error", str(e)[:500])
            raise
        latency = int((time.time() - t0) * 1000)
        choice = (body.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        usage = body.get("usage") or {}
        tin, tout = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        served, cost = resolve_served(body.get("model"), service, tin, tout)
        policy = body.get("databricks_service_policy")
        tool_calls = [
            {"id": tc.get("id"), "name": tc["function"]["name"], "arguments": json.loads(tc["function"].get("arguments") or "{}")}
            for tc in (msg.get("tool_calls") or [])
        ]
        res = LLMResult(text=_content_text(msg.get("content")), tool_calls=tool_calls, model_service=service, served_model=served,
                        input_tokens=tin, output_tokens=tout, latency_ms=latency, cost_eur=cost, policy=policy, raw_message=msg)
        span.set_outputs({"text": res.text[:4000], "tool_calls": tool_calls})
        span.set_attributes({"viewo.model_service": service, "viewo.served_model": served or "", "viewo.cost_eur": round(cost, 6),
                             "viewo.input_tokens": tin, "viewo.output_tokens": tout, "viewo.use_case": use_case or ""})
    if ctx.first_token_ms is None:
        ctx.first_token_ms = int((time.time() - ctx.t0) * 1000)
    if policy:
        status = "blocked_by_policy"
        ctx.emit("guardrail", agent=agent, layer="Unity AI Gateway · service policy", decision="DENY", detail=policy)
    ctx.add_step(Step(agent, "llm", step_name, service, served, tin, tout, latency, round(cost, 6), status))
    ctx.emit("llm_end", agent=agent, step=step_name, model_service=service, served_model=served, latency_ms=latency,
             input_tokens=tin, output_tokens=tout, cost_eur=round(cost, 6), tool_calls=[t["name"] for t in tool_calls])
    return res
