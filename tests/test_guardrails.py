"""Deterministic agent guardrails: these rules must hold no matter what the LLM says."""
from care import guardrails
from care.events import TurnContext


def ctx():
    return TurnContext(session_id="test")


def test_claim_allowed_with_evidence_under_limit():
    g = guardrails.check_claim(ctx(), {"amount_inc_vat_eur": 0.55, "cdr_id": "CDR-GOLD-000001", "reason": "legacy code"})
    assert g == {"allowed": True, "requires_human_approval": False}


def test_claim_denied_without_evidence():
    assert guardrails.check_claim(ctx(), {"amount_inc_vat_eur": 3.0})["allowed"] is False


def test_claim_above_limit_needs_human():
    g = guardrails.check_claim(ctx(), {"amount_inc_vat_eur": 80.0, "cdr_id": "X"})
    assert g["allowed"] and g["requires_human_approval"]


def test_consent_only_on_explicit_yes():
    assert guardrails.check_consent(ctx(), True, "remote_reboot") is True
    assert guardrails.check_consent(ctx(), None, "remote_reboot") is False
    assert guardrails.check_consent(ctx(), False, "remote_reboot") is False


def test_pii_is_redacted_from_spoken_text():
    c = ctx()
    out = guardrails.mask_pii(c, "Your IBAN IE29VWBK93115212344217 and PIN 4817 are on file")
    assert "IE29" not in out and "4817" not in out
    assert any(s.step_name == "mask_pii_output" for s in c.steps)


def test_clean_text_untouched():
    assert guardrails.mask_pii(ctx(), "Your bill is two euro fifty-three higher.") == "Your bill is two euro fifty-three higher."


def test_national_id_is_never_spoken_back():
    out = guardrails.mask_pii(ctx(), "Your DNI 71234217C is on file.")
    assert "71234217" not in out and "[ID hidden]" in out
