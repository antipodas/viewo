"""Graph routing is deterministic: identity (DNI, then PIN) before data, consent before action, policy blocks short-circuit."""
import asyncio

from care.agents import orchestrator as o
from care.events import TurnContext


def cfg(s):
    return {"configurable": {"ctx": TurnContext(session_id=s.session_id), "session": s}}


def perception(*intents, consent=None):
    return {"perception": {"intents": [{"intent": i, "domain": d} for i, d in intents], "consent": consent}}


def test_unverified_account_request_goes_to_authentication():
    s = o.Session(session_id="t1")
    assert o.route_after_perceive(perception(("billing_query", "billing")), cfg(s)) == "authenticate"
    assert [i["intent"] for i in s.pending_intents] == ["billing_query"]


def test_unverified_off_topic_message_is_redirected_without_asking_for_the_pin():
    # Found by the in_scope judge (eval v4): refusing a poem and then asking for the PIN is a bad experience.
    s = o.Session(session_id="t1b")
    assert o.route_after_perceive(perception(("other", None)), cfg(s)) == "compose"
    pin_given = {"perception": {"intents": [], "consent": None, "security_pin": "4817"}}
    assert o.route_after_perceive(pin_given, cfg(s)) == "authenticate"


def test_policy_block_short_circuits_everything():
    s = o.Session(session_id="t2", verified=True)
    assert o.route_after_perceive({**perception(("wifi_issue", "tech_support")), "blocked": {"policy": "jailbreak"}}, cfg(s)) == "compose"


def test_consent_answer_routes_to_action_only_when_action_pending():
    s = o.Session(session_id="t3", verified=True, pending_action={"action": "remote_reboot"})
    assert o.route_after_perceive(perception(("confirmation", None), consent=True), cfg(s)) == "execute_action"
    s2 = o.Session(session_id="t4", verified=True)
    assert o.route_after_perceive(perception(("confirmation", None), consent=True), cfg(s2)) == "compose"


def test_verified_with_intents_goes_to_discovery():
    s = o.Session(session_id="t5", verified=True)
    assert o.route_after_perceive(perception(("billing_query", "billing"), ("wifi_issue", "tech_support")), cfg(s)) == "discover_agents"


def test_session_roundtrip_for_lakebase_memory():
    s = o.Session(session_id="t6", verified=True, refunded_eur=0.55, pending_action={"action": "remote_reboot"}, intents_seen=["billing_query"])
    r = o.Session.from_json(s.to_json())
    assert r == s


def test_claim_reference_is_spelled_deterministically():
    # Left to the model, the reference was copied from the prompt's example instead of the real claim id.
    assert o.spell_reference("CLM-AC76A44E") == "A-four-four-E"
    assert o.spell_reference("CLM-ADD27741") == "seven-seven-four-one"


def test_amounts_are_spelled_for_voice():
    assert o.spell_eur(107.52) == "one hundred and seven euro fifty-two"
    assert o.spell_eur(2.53) == "two euro fifty-three"
    assert o.spell_eur(0.99) == "ninety-nine cents"
    assert o.spell_eur(0.55) == "fifty-five cents"
    assert o.spell_eur(-1.98) == "one euro ninety-eight"
    assert o.spell_eur(None) is None


def test_spoken_values_follow_the_customer_language():
    # Found by the same_language judge (eval v4): a Spanish reply spelled the claim reference in Russian and English.
    assert o.spell_reference("CLM-AC76A44E", "es") == "A-cuatro-cuatro-E"
    assert o.spell_eur(107.52, "es") == "ciento siete euros con cincuenta y dos céntimos"
    assert o.spell_eur(0.99, "es") == "noventa y nueve céntimos"
    assert o.spell_eur(21.01, "es") == "veintiún euros con un céntimo"
    assert o.interim_message("Alex", ["billing_query", "wifi_issue"], "es").startswith("Gracias, Alex")
    assert "you're verified" in o.interim_message("Alex", ["billing_query", "wifi_issue"], "en")


def test_incident_time_is_spoken_in_irish_local_time():
    # The model once turned "21:07 UTC" into "nine past nine"; Ireland is UTC+1 in October.
    from datetime import datetime, timezone
    now = datetime(2026, 10, 20, 9, 0, tzinfo=timezone.utc)
    assert o.spell_since("2026-10-19 21:07 UTC (about 22:07 Irish time)", "en", now) == "last night at 10:07 pm"
    assert o.spell_since("2026-10-19T21:07:00+00:00", "es", now) == "anoche a las 22:07"
    assert o.spell_since("since the update", "en", now) is None


def test_national_id_is_read_from_speech_and_checksum_validated():
    assert o.national_id_from(None, "Of course, my DNI is 7 1 2 3 4 2 1 7 C.") == "71234217C"
    assert o.national_id_from("71234217c", "seven one two three four two one seven C") == "71234217C"
    # A wrong control letter is kept (the CRM lookup fails and the customer is asked again), a valid candidate wins.
    assert o.national_id_from("71234217A", "it's 71234217-C") == "71234217C"
    assert o.national_id_from("71234217A", "") == "71234217A"
    assert o.national_id_from(None, "My PIN is 4 8 1 7.") is None


def test_unverified_dni_alone_goes_to_authentication():
    s = o.Session(session_id="t7")
    dni_given = {"perception": {"intents": [], "consent": None, "national_id": "71234217C"}}
    assert o.route_after_perceive(dni_given, cfg(s)) == "authenticate"


def _auth(monkeypatch, s, **perception):
    calls = []

    async def fake_call_tool(ctx, agent, name, args):
        calls.append(name)
        if name == "crm_identify_by_national_id":
            return {"found": True, "customer_id": "CUST-004217", "first_name": "Alex"} if args["national_id"] == "71234217C" else {"found": False}
        if name == "crm_verify_identity":
            return {"verified": args["security_pin"] == "4817"}
        return {"customer_id": "CUST-004217", "full_name": "Alex Byrne"}

    monkeypatch.setattr(o.tools, "call_tool", fake_call_tool)
    c = cfg(s)
    asyncio.run(o.authenticate({"perception": {"intents": [], **perception}}, c))
    q = c["configurable"]["ctx"].queue
    events = [q.get_nowait() for _ in range(q.qsize())]
    return calls, [e["status"] for e in events if e["type"] == "auth"]


def test_identity_is_dni_first_then_pin(monkeypatch):
    # The caller is never identified (or named) from the calling number: no DNI → no CRM lookup at all.
    s = o.Session(session_id="t8", caller_ani="0871234217")
    assert _auth(monkeypatch, s) == ([], ["id_requested"])
    assert not o.identified(s)
    assert _auth(monkeypatch, s, national_id="71234217A") == (["crm_identify_by_national_id"], ["id_not_found"])
    assert _auth(monkeypatch, s, security_pin="4817") == ([], ["id_requested"])  # a PIN before the DNI verifies nothing
    assert _auth(monkeypatch, s, national_id="71234217C") == (["crm_identify_by_national_id"], ["pin_requested"])
    assert o.identified(s) and not s.verified
    assert _auth(monkeypatch, s, security_pin="4817") == (["crm_verify_identity", "crm_get_customer_profile"], ["verified"])
    assert s.verified


def test_dni_and_pin_in_one_sentence_verify_in_one_turn(monkeypatch):
    s = o.Session(session_id="t9")
    calls, statuses = _auth(monkeypatch, s, national_id="71234217C", security_pin="4817")
    assert calls == ["crm_identify_by_national_id", "crm_verify_identity", "crm_get_customer_profile"] and statuses == ["verified"]


def _two_agents(monkeypatch, tech_first=True):
    async def tech(ctx, **kw):
        await asyncio.sleep(0 if tech_first else 0.05)
        return {"agent": "tech_support_agent", "status": "ok", "pending_action": {"action": "remote_reboot"}}

    async def bill(ctx, **kw):
        await asyncio.sleep(0.05 if tech_first else 0)
        return {"agent": "billing_agent", "status": "ok", "claims": [{"amount_eur": 0.55}]}

    said = []

    async def fake_compose(ctx, s, state, results, already_said, mode=None):
        said.append((mode, [r["agent"] for r in results]))
        return f"{mode}:{'+'.join(r['agent'] for r in results)}"

    monkeypatch.setattr(o.tech_support, "run", tech)
    monkeypatch.setattr(o.billing, "run", bill)
    monkeypatch.setattr(o, "_compose", fake_compose)
    s = o.Session(session_id="t10", verified=True, customer={"full_name": "Alex Byrne"},
                  pending_intents=[{"intent": "billing_query", "domain": "billing"}, {"intent": "wifi_issue", "domain": "tech_support"}])
    agents = [{"agent_id": "billing_agent", "handles_intents": ["billing_query"]}, {"agent_id": "tech_support_agent", "handles_intents": ["wifi_issue"]}]
    return s, agents, said


def test_open_question_holds_the_other_topic_until_the_customer_answers(monkeypatch):
    # Found in rehearsal: the WiFi reboot question was asked and, without waiting, the bill was explained ("verified" twice).
    s, agents, said = _two_agents(monkeypatch, tech_first=True)
    out = asyncio.run(o.dispatch({"agents": agents}, cfg(s)))
    assert out["answer_spoken"] == "ask_first:tech_support_agent" and out["results"] == []
    assert [r["agent"] for r in s.held_results] == ["billing_agent"] and s.verified_announced
    assert s.refunded_eur == 0.55  # the refund is registered when computed; only the telling waits
    assert asyncio.run(o.compose(out, cfg(s)))["answer"] == "ask_first:tech_support_agent"  # not composed or spoken twice
    # Next turn ("yes, go ahead"): the action result first, then the topic that was waiting.
    nxt = asyncio.run(o.compose({"results": [{"agent": "tech_support_agent", "status": "ok"}]}, cfg(s)))
    assert nxt["answer"] == "follow_up:tech_support_agent+billing_agent" and s.held_results == []
    # A held topic is told, never recomputed, even if the customer asks about it again.
    s.held_results = [{"agent": "billing_agent"}]
    assert o.route_after_perceive(perception(("billing_query", "billing")), cfg(s)) == "compose"


def test_result_without_question_is_told_progressively(monkeypatch):
    s, agents, said = _two_agents(monkeypatch, tech_first=False)
    out = asyncio.run(o.dispatch({"agents": agents}, cfg(s)))
    assert "answer_spoken" not in out and s.held_results == []
    assert said == [("partial", ["billing_agent"])] and [r["agent"] for r in out["results"]] == ["tech_support_agent"]


def _retention(monkeypatch, band, refunded=0.55):
    calls = []

    async def fake_call_tool(ctx, agent, name, args):
        calls.append((name, args))
        return {"followup_id": "RET-1", "already_registered": False}

    monkeypatch.setattr(o.tools, "call_tool", fake_call_tool)
    s = o.Session(session_id="ret", verified=True, refunded_eur=refunded,
                  customer={"customer_id": "CUST-000042", "churn_risk": 0.41 if band == "high" else 0.03, "churn_risk_band": band,
                            "churn_model_version": "2", "churn_drivers": ["cancellation_90d"]})
    ctx = cfg(s)["configurable"]["ctx"]
    asyncio.run(o.retention_rule(ctx, s))
    asyncio.run(o.retention_rule(ctx, s))  # second turn: never booked twice
    return calls, s


def test_high_churn_risk_after_a_service_failure_books_one_loyalty_callback(monkeypatch):
    calls, s = _retention(monkeypatch, "high")
    assert [c[0] for c in calls] == ["crm_create_retention_followup"] and s.retention_followup["booked"]
    assert calls[0][1]["model_version"] == "2" and calls[0][1]["conversation_id"] == "ret"


def test_low_churn_risk_or_no_failure_books_nothing(monkeypatch):
    calls, s = _retention(monkeypatch, "low")
    assert calls == [] and s.retention_followup["booked"] is False
    calls, s = _retention(monkeypatch, "high", refunded=0.0)
    assert calls == [] and s.retention_followup is None
