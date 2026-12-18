"""Agent-level guardrails (deterministic, in code). They complement the gateway-level service policies
(jailbreak detection, registered-agent check) and Unity Catalog governance (no raw PII in serving tables)."""
from __future__ import annotations

import re

from . import config
from .events import Step, TurnContext

IBAN_RE = re.compile(r"\bIE\d{2}\s?[A-Z]{4}(?:\s?\d){14}\b", re.I)
PIN_RE = re.compile(r"\b(?:PIN|pin)\D{0,12}\d{4}\b")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,16}\b")
DNI_RE = re.compile(r"\b\d{8}\s?-?[A-Z]\b", re.I)


def mask_pii(ctx: TurnContext, text: str, agent: str = "orchestrator") -> str:
    """Redact IBANs, PINs, national IDs (DNI) and card-like numbers before anything leaves the platform (voice, chat, logs)."""
    hits = len(IBAN_RE.findall(text)) + len(PIN_RE.findall(text)) + len(CARD_RE.findall(text)) + len(DNI_RE.findall(text))
    if not hits:
        return text
    text = IBAN_RE.sub("[IBAN hidden]", text)
    text = PIN_RE.sub("PIN [hidden]", text)
    text = CARD_RE.sub("[number hidden]", text)
    text = DNI_RE.sub("[ID hidden]", text)
    ctx.add_step(Step(agent, "guardrail", "mask_pii_output", latency_ms=1))
    ctx.emit("guardrail", agent=agent, layer="Agent · output guardrail", decision="REDACT", detail={"pii_masked": hits})
    return text


def check_claim(ctx: TurnContext, claim: dict) -> dict:
    """Billing policy: only claim charges backed by evidence; above the limit a human must approve."""
    amount = float(claim.get("amount_inc_vat_eur") or 0)
    has_evidence = bool(claim.get("cdr_id") or claim.get("reason"))
    decision = "ALLOW" if has_evidence and amount > 0 else "DENY"
    needs_human = amount > config.CLAIM_AUTO_APPROVAL_LIMIT_EUR
    ctx.add_step(Step("billing_agent", "guardrail", "claim_policy", latency_ms=1, status="ok" if decision == "ALLOW" else "blocked"))
    ctx.emit("guardrail", agent="billing_agent", layer="Agent · claims policy", decision=decision,
             detail={"amount_eur": amount, "evidence": has_evidence, "auto_limit_eur": config.CLAIM_AUTO_APPROVAL_LIMIT_EUR,
                     "requires_human_approval": needs_human})
    return {"allowed": decision == "ALLOW", "requires_human_approval": needs_human}


def check_consent(ctx: TurnContext, consent: bool | None, action: str) -> bool:
    ok = consent is True
    ctx.add_step(Step("tech_support_agent", "guardrail", "consent_policy", latency_ms=1, status="ok" if ok else "blocked"))
    ctx.emit("guardrail", agent="tech_support_agent", layer="Agent · explicit consent", decision="ALLOW" if ok else "HOLD",
             detail={"action": action, "consent": consent})
    return ok
