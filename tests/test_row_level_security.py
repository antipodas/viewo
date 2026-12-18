"""Row-level security: the Lakebase grant minted by a correct PIN is attached in code, hidden from the models and the traces, and
the MCP write tools refuse anything that is not the verified caller's (lakebase/agent_rls.sql)."""
import asyncio
import importlib
import sys
import types
from pathlib import Path

from care import tools
from care.events import TurnContext

ROOT = Path(__file__).resolve().parent.parent


class _Tool:
    def __init__(self, name, props, required=()):
        self.name, self.description = name, name
        self.inputSchema = {"type": "object", "properties": props, "required": list(required)}


def _fake_mcp(monkeypatch, returns):
    sent = []
    listed = [_Tool("crm_verify_identity", {"customer_id": {}, "security_pin": {}}),
              _Tool("bss_get_invoices", {"customer_id": {}, "session_grant": {}}, ["customer_id"])]
    monkeypatch.setattr(tools, "_specs", {})
    monkeypatch.setattr(tools, "_scoped", set())
    monkeypatch.setattr(tools, "mcp", lambda: types.SimpleNamespace(list_tools=lambda: listed))
    monkeypatch.setattr(tools, "_call_sync", lambda name, args: sent.append((name, dict(args))) or dict(returns[name]))
    return sent


def test_models_never_see_the_grant_parameter(monkeypatch):
    _fake_mcp(monkeypatch, {})
    spec = tools.discover_tools(force=True)["bss_get_invoices"]["function"]["parameters"]
    assert "session_grant" not in spec["properties"] and spec["required"] == ["customer_id"]
    assert tools._scoped == {"bss_get_invoices"}


def test_grant_is_kept_in_code_and_attached_to_scoped_tools(monkeypatch):
    sent = _fake_mcp(monkeypatch, {"crm_verify_identity": {"verified": True, "session_grant": "g-123"},
                                   "bss_get_invoices": {"invoices": []}})
    ctx = TurnContext(session_id="rls")
    out = asyncio.run(tools.call_tool(ctx, "orchestrator", "crm_verify_identity", {"customer_id": "CUST-004217", "security_pin": "4817"}))
    assert out == {"verified": True, "session_bound": True} and ctx.session_grant == "g-123"
    asyncio.run(tools.call_tool(ctx, "billing_agent", "bss_get_invoices", {"customer_id": "CUST-004217"}))
    assert sent[-1] == ("bss_get_invoices", {"customer_id": "CUST-004217", "session_grant": "g-123"})
    assert "crm_verify_identity" not in tools._scoped and "session_grant" not in sent[0][1]
    events = [ctx.queue.get_nowait() for _ in range(ctx.queue.qsize())]
    assert "g-123" not in repr(events)  # never in the UI stream (nor in span inputs/outputs, which use the same dicts)


def _server(monkeypatch, own_rows):
    sys.path.insert(0, str(ROOT / "apps" / "bss_oss_mcp"))
    import db  # noqa: E402
    monkeypatch.setattr(db, "query", lambda sql, params=(): [])
    monkeypatch.setattr(db, "query_as_session", lambda grant, sql, params=(): own_rows if grant == "g-123" else [])
    writes = []
    monkeypatch.setattr(db, "execute", lambda sql, params=(): writes.append(sql))
    server = importlib.import_module("server")
    return server, writes


def test_write_tools_refuse_a_record_that_is_not_the_callers(monkeypatch):
    server, writes = _server(monkeypatch, own_rows=[])
    assert server.bss_create_billing_claim("CUST-000001", "INV-1", 0.55, "r", "e", session_grant="g-123")["refused"]
    assert server.oss_remote_reboot_router("VSH6-000001", session_grant="g-123")["refused"]
    assert server.oss_open_tech_ticket("CUST-000001", "VSH6-000001", "wifi", "d", "a", session_grant="g-123")["refused"]
    assert server.oss_remote_reboot_router("VSH6-004217")["refused"]  # no grant at all → fails closed
    assert writes == []


def test_write_tools_act_on_the_verified_callers_own_router(monkeypatch):
    server, writes = _server(monkeypatch, own_rows=[{"?column?": 1}])
    assert server.oss_remote_reboot_router("VSH6-004217", session_grant="g-123")["status"] == "completed"
    assert len(writes) == 1
