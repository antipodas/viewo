"""Hardening from the 2026-10-21 audit: presenter-only demo controls, no double refund per call record, shared Lakebase helper."""
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from starlette.requests import Request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "care_agent"))
import main  # noqa: E402
from care.agents import orchestrator  # noqa: E402


def _req(email: str | None) -> Request:
    headers = [(b"x-forwarded-email", email.encode())] if email else []
    return Request({"type": "http", "method": "POST", "path": "/api/demo/reset", "headers": headers})


def test_demo_controls_only_for_listed_presenters(monkeypatch):
    monkeypatch.setattr(main, "IN_DATABRICKS_APPS", True)
    monkeypatch.setattr(main, "DEMO_ADMINS", {"presenter@example.com"})
    assert main.demo_presenter(_req("Presenter@Example.com")) == "presenter@example.com"
    for who in ("someone.else@example.com", None):
        with pytest.raises(HTTPException) as e:
            main.demo_presenter(_req(who))
        assert e.value.status_code == 403


def test_demo_controls_open_locally_without_the_apps_proxy(monkeypatch):
    monkeypatch.setattr(main, "IN_DATABRICKS_APPS", False)
    assert main.demo_presenter(_req(None)) == "local-dev"


def test_claim_from_an_earlier_call_is_flagged_and_not_counted_again():
    r = {"agent": "billing_agent", "status": "ok", "analysis": {"differences": [], "wrong_charges": []},
         "claims": [{"claim_id": "CLM-1A2B3C4D", "amount_eur": 0.55, "status": "approved_auto_refund", "already_registered": True}]}
    brief = orchestrator._agent_brief(r, "en")
    assert brief["claims"][0]["already_registered_on_an_earlier_call"] is True


def test_lakebase_helper_is_identical_in_both_apps():
    a = (ROOT / "apps" / "bss_oss_mcp" / "lakebase.py").read_text()
    b = (ROOT / "apps" / "care_agent" / "care" / "lakebase.py").read_text()
    assert a == b, "apps/*/lakebase.py are deployed separately but must stay identical — copy the change to both"


def test_incident_time_comes_from_telemetry_not_the_model():
    from datetime import datetime, timezone

    from care.agents.tech_support import incident_start
    router = {"events_48h": [{"ts": "2026-10-20T20:52:00", "event": "FIRMWARE_AUTO_UPDATE"},
                             {"ts": "2026-10-20T21:07:00", "event": "WLAN_RADIO_INIT_FAILED"}]}
    since = incident_start(router)
    assert since == "2026-10-20T21:07:00"
    assert orchestrator.spell_since(since, "en", now=datetime(2026, 10, 21, 12, tzinfo=timezone.utc)) == "last night at 10:07 pm"
