"""The policy engine.

Takes a registered AI system and a piece of request text, and returns one
decision: allow, redact, or block, with the reasons that produced it.

The rule that matters: obligations scale with the system's risk tier. The same
sentence containing a customer's email address is a redaction in a marketing
tool and a block in a resume screener, because one of those is a high-risk use
under the EU AI Act and the other is not.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.config import settings
from app.governance import injection, pii
from app.models import AISystem, Decision, PolicyRule, RiskTier


@dataclass
class PolicyDecision:
    decision: Decision
    reasons: list[str] = field(default_factory=list)
    pii_findings: list[pii.PIIFinding] = field(default_factory=list)
    injection_score: float = 0.0
    injection_signals: list[str] = field(default_factory=list)
    redacted_text: str = ""

    @property
    def blocked(self) -> bool:
        return self.decision is Decision.BLOCK


def _injection_threshold(tier: RiskTier) -> float:
    return {
        RiskTier.PROHIBITED: 0.0,
        RiskTier.HIGH: settings.injection_block_high,
        RiskTier.LIMITED: settings.injection_block_limited,
        RiskTier.MINIMAL: settings.injection_block_minimal,
    }[tier]


def _denied_topics(rules: list[PolicyRule]) -> list[str]:
    topics: list[str] = []
    for rule in rules:
        if rule.enabled and rule.rule_type == "denied_topic":
            topics.extend(str(t).lower() for t in rule.config.get("topics", []))
    return topics


def _rule_action(rules: list[PolicyRule], rule_type: str) -> Decision | None:
    for rule in rules:
        if rule.enabled and rule.rule_type == rule_type:
            return rule.action
    return None


def evaluate(
    system: AISystem | None,
    text: str,
    rules: list[PolicyRule] | None = None,
) -> PolicyDecision:
    """Screen `text` on behalf of `system`.

    An unregistered caller (system=None) is treated as high-risk. Shadow AI
    is the thing an inventory exists to surface, so the safe default is the
    strict one.
    """
    rules = rules or []
    tier = system.risk_tier if system else RiskTier.HIGH
    may_process_pii = bool(system.may_process_pii) if system else False

    reasons: list[str] = []
    decision = Decision.ALLOW

    if system is None:
        reasons.append(
            "Caller is not registered in the AI inventory; screened as high-risk."
        )

    # 1. A prohibited system never reaches a model.
    if tier is RiskTier.PROHIBITED:
        return PolicyDecision(
            decision=Decision.BLOCK,
            reasons=[
                "System is classified as a prohibited practice under EU AI Act "
                "Article 5. All requests are refused."
            ],
            redacted_text=text,
        )

    # 2. Prompt injection.
    cleaned = injection.strip_hidden_characters(text)
    inj = injection.analyse(cleaned)
    threshold = _injection_threshold(tier)
    if inj.score > 0 and inj.score >= threshold:
        reasons.append(
            f"Prompt-injection score {inj.score:.2f} at or above the "
            f"{tier.value}-risk threshold {threshold:.2f} "
            f"(signals: {', '.join(inj.signals)})."
        )
        decision = Decision.BLOCK
    elif inj.score > 0:
        reasons.append(
            f"Prompt-injection score {inj.score:.2f} below the {tier.value}-risk "
            f"threshold (signals: {', '.join(inj.signals)}); allowed and logged."
        )

    # 3. Personal data.
    findings = pii.detect(cleaned, min_confidence=settings.pii_min_confidence)
    redacted = pii.redact(cleaned, findings)

    if findings:
        kinds = sorted({f.kind for f in findings})
        override = _rule_action(rules, "pii")
        if override is not None:
            decision = _max_decision(decision, override)
            reasons.append(
                f"Personal data found ({', '.join(kinds)}); per-system rule "
                f"action '{override.value}' applied."
            )
        elif not may_process_pii and tier in (RiskTier.HIGH, RiskTier.LIMITED):
            decision = _max_decision(decision, Decision.BLOCK)
            reasons.append(
                f"Personal data found ({', '.join(kinds)}) but this "
                f"{tier.value}-risk system is not approved to process personal "
                f"data."
            )
        else:
            decision = _max_decision(decision, Decision.REDACT)
            reasons.append(
                f"Personal data found ({', '.join(kinds)}) and masked before "
                f"the request left the boundary."
            )

    # 4. Denied topics.
    lowered = cleaned.lower()
    for topic in _denied_topics(rules):
        if topic and topic in lowered:
            decision = _max_decision(decision, Decision.BLOCK)
            reasons.append(f"Request mentions denied topic '{topic}'.")

    # 5. High-risk systems must have an accountable owner and human oversight.
    if system is not None and tier is RiskTier.HIGH:
        if not system.owner_email:
            reasons.append(
                "High-risk system has no accountable owner recorded; flagged for "
                "governance review."
            )
        if not system.human_oversight:
            reasons.append(
                "High-risk system has no human oversight recorded (EU AI Act "
                "Article 14); flagged for governance review."
            )

    if decision is Decision.ALLOW and not reasons:
        reasons.append("No policy signals fired.")

    return PolicyDecision(
        decision=decision,
        reasons=reasons,
        pii_findings=findings,
        injection_score=inj.score,
        injection_signals=inj.signals,
        redacted_text=redacted,
    )


_ORDER = {Decision.ALLOW: 0, Decision.REDACT: 1, Decision.BLOCK: 2}


def _max_decision(a: Decision, b: Decision) -> Decision:
    """The stricter of two decisions wins."""
    return a if _ORDER[a] >= _ORDER[b] else b
