"""A/B routing: each retry may land on a different model, and each one has its own `thinking` contract
(Sonnet/Opus 5.5 want "between_tools" to turn it off, open-weights models reject the field) — evidence/gateway_policies.md §4."""
import asyncio
import json

import httpx
from openai import BadRequestError

from care import llm
from care.events import TurnContext


def _bad_request(message: str) -> BadRequestError:
    response = httpx.Response(400, request=httpx.Request("POST", "https://gateway.invalid/chat/completions"))
    return BadRequestError(message, response=response, body=None)


class _Raw:
    def __init__(self, body: dict):
        self.http_response = httpx.Response(200, content=json.dumps(body).encode())


class _FakeClient:
    """Fails like the gateway did on 2026-10-20: Sonnet route first, then the gpt-oss route, then succeeds."""

    def __init__(self, errors: list[str]):
        self.errors, self.calls = list(errors), []
        self.chat = self
        self.completions = self
        self.with_raw_response = self

    async def create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs.get("extra_body"))))
        if self.errors:
            raise _bad_request(self.errors.pop(0))
        return _Raw({"model": "gpt-oss-120b", "choices": [{"message": {"content": "{\"ok\": true}"}}],
                     "usage": {"prompt_tokens": 10, "completion_tokens": 2}})


def test_thinking_contract_adapts_across_routed_destinations(monkeypatch, tmp_path):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"file://{tmp_path}")
    fake = _FakeClient(['To turn thinking off on this model, send "thinking": {"type": "between_tools"}',
                        'Bad request: json: unknown field "thinking"'])
    monkeypatch.setattr(llm, "client", lambda: fake)
    res = asyncio.run(llm.chat(TurnContext(session_id="t"), agent="tech_support_agent", step_name="diagnose", service_key="wifi",
                               messages=[{"role": "user", "content": "x"}]))
    assert res.json() == {"ok": True}
    assert fake.calls == [{"thinking": {"type": "disabled"}}, {"thinking": {"type": "between_tools"}}, None]


def test_billing_starts_with_the_primary_models_thinking_contract(monkeypatch, tmp_path):
    # Gateway inference tables showed every billing call failing once (HTTP 400) before this: Sonnet 5.5 is the primary.
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"file://{tmp_path}")
    fake = _FakeClient(['Bad request: json: unknown field "thinking"'])  # the 20 % gpt-oss challenger route
    monkeypatch.setattr(llm, "client", lambda: fake)
    asyncio.run(llm.chat(TurnContext(session_id="t"), agent="billing_agent", step_name="compare", service_key="billing",
                         messages=[{"role": "user", "content": "x"}]))
    assert fake.calls == [{"thinking": {"type": "between_tools"}}, None]


def test_unrelated_bad_request_is_not_retried(monkeypatch, tmp_path):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"file://{tmp_path}")
    fake = _FakeClient(["Bad request: max_tokens too large"])
    monkeypatch.setattr(llm, "client", lambda: fake)
    try:
        asyncio.run(llm.chat(TurnContext(session_id="t"), agent="billing_agent", step_name="compare", service_key="billing",
                             messages=[{"role": "user", "content": "x"}]))
        raise AssertionError("expected BadRequestError")
    except BadRequestError:
        pass
    assert len(fake.calls) == 1
