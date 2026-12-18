"""Demo control: re-anchoring the network data to the demo day, and least privilege on tools (the supervisor tools on the same MCP
server — ops_reset_demo — must never run from an agent, even if the model names them)."""
import asyncio
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd

import network
from care.agents import base
from care.events import TurnContext

ROUTERS = pd.DataFrame(dict(router_serial=[network.GOLDEN_ROUTER] + [f"VSH6-{i:06d}" for i in range(1, 200)] + ["VSH5-000900"],
                            customer_id=[f"CUST-{i:06d}" for i in range(201)], model=["Viewo Smart Hub 6"] * 200 + ["Viewo Smart Hub 5"],
                            firmware_version=["3.4.1"] * 200 + ["2.9.7"]))


def test_failure_is_always_the_evening_before_the_demo_day():
    for anchor in (date(2026, 10, 28), date(2026, 11, 2)):  # across the end of Irish summer time (25 Oct)
        files = network.telemetry(ROUTERS, anchor, np.random.default_rng(42))
        days = sorted(k.rsplit("_", 1)[1][:8] for k in files)
        yday = anchor - timedelta(days=1)
        assert len(days) == 7 and days[-1] == yday.strftime("%Y%m%d")
        tel = pd.concat(files.values())
        golden = tel[tel.router_serial == network.GOLDEN_ROUTER].sort_values("event_ts")
        fail = golden[golden.event_type == "WLAN_RADIO_INIT_FAILED"].event_ts.tolist()
        assert fail == [f"{yday}T21:07:00"]
        assert golden.iloc[-1].wifi_led == "off" and golden.iloc[-1].firmware_version == "3.4.2"


def test_reference_dates_follow_the_anchor():
    ref = network.reference(date(2026, 11, 2))
    assert ref["network/known_issues/known_issues.json"].set_index("issue_id").loc["KI-2026-117", "opened_on"] == "2026-10-24"
    assert ref["network/incidents/incidents.csv"].set_index("incident_id").loc["INC-55120", "started_at"] == "2026-11-01T14:10:00"


def test_tool_not_assigned_to_the_agent_is_never_called(monkeypatch):
    calls = []

    async def fake_chat(ctx, **kw):
        if calls or kw["step_name"] != "plan_tools#1":
            return SimpleNamespace(tool_calls=[], text="DONE")
        return SimpleNamespace(text=None, tool_calls=[{"id": "1", "name": "ops_reset_demo", "arguments": {}},
                                                     {"id": "2", "name": "oss_get_router_status", "arguments": {"customer_id": "CUST-004217"}}])

    async def fake_call_tool(ctx, agent, name, args):
        calls.append(name)
        return {"ok": True}

    monkeypatch.setattr(base.llm, "chat", fake_chat)
    monkeypatch.setattr(base.tools, "call_tool", fake_call_tool)
    monkeypatch.setattr(base.tools, "specs_for", lambda names: [])
    out = asyncio.run(base.tool_loop(TurnContext(session_id="t"), agent="tech_support_agent", system="s", user="u",
                                     tool_names=["oss_get_router_status"], max_iter=2))
    assert calls == ["oss_get_router_status"]
    assert "not assigned" in out["ops_reset_demo"][0]["result"]["error"]
