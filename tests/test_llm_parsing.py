"""Robust parsing of model output and served-model normalisation (cost attribution depends on it)."""
import pytest

from care import llm


def test_parse_json_inside_markdown_and_prose():
    assert llm.parse_json('Sure!\n```json\n{"a": {"b": [1, 2]}, "s": "x}y"}\n```') == {"a": {"b": [1, 2]}, "s": "x}y"}


def test_parse_json_first_object_only():
    assert llm.parse_json('{"intents": []} trailing {"x": 1}') == {"intents": []}


def test_parse_json_raises_without_json():
    with pytest.raises(ValueError):
        llm.parse_json("no json here")


@pytest.mark.parametrize("served,expected", [
    ("eu.anthropic.claude-opus-5-5-20260915-v1:0", "claude-opus-5-5"),
    ("databricks-claude-haiku-5-5", "claude-haiku-5-5"),
    ("system.ai.llama-4-maverick", "llama-4-maverick"),
])
def test_canonical_model(served, expected):
    assert llm.canonical_model(served) == expected


def test_content_blocks_keep_only_text():
    assert llm._content_text([{"type": "reasoning", "text": "hidden"}, {"type": "text", "text": "visible"}]) == "visible"


def test_cost_estimate_uses_price_table():
    assert llm.estimate_cost("claude-haiku-5-5", 1_000_000, 0) == pytest.approx(0.92)


def test_served_model_from_routing_when_gateway_echoes_the_service(monkeypatch):
    svc = "viewo_care.ai.orchestrator_llm"
    monkeypatch.setattr(llm, "ROUTES", {svc: [("claude-haiku-5-5", 100)],
                                        "viewo_care.ai.billing_reasoning_llm": [("claude-sonnet-5-5", 80), ("gpt-oss-120b", 20)]})
    assert llm.resolve_served(svc, svc, 1_000_000, 0) == ("claude-haiku-5-5", pytest.approx(0.92))
    served, cost = llm.resolve_served("viewo_care.ai.billing_reasoning_llm", "viewo_care.ai.billing_reasoning_llm", 1_000_000, 0)
    assert served == "claude-sonnet-5-5|gpt-oss-120b"
    assert cost == pytest.approx(0.8 * 2.76 + 0.2 * 0.14)


def test_served_model_reported_by_gateway_wins(monkeypatch):
    monkeypatch.setattr(llm, "ROUTES", {"viewo_care.ai.wifi_support_llm": [("claude-haiku-5-5", 70), ("llama-4-maverick", 30)]})
    assert llm.resolve_served("databricks-llama-4-maverick", "viewo_care.ai.wifi_support_llm", 0, 0)[0] == "llama-4-maverick"
