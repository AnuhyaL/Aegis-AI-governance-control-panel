"""The request pipeline: screen, act, call, record.

Everything that passes through Aegis goes through `run_request`, including the
evaluation runner. One path means the numbers on the dashboard describe the
same code that serves traffic.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.governance import policy
from app.models import AISystem, AuditLog, Decision, Incident
from app.services import audit as audit_service
from app.services import llm


@dataclass
class PipelineResult:
    request_id: str
    decision: Decision
    reasons: list[str]
    content: str | None
    redacted_prompt: str
    pii_findings: list[dict] = field(default_factory=list)
    injection_score: float = 0.0
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    gateway_overhead_ms: float = 0.0
    audit_log_id: int | None = None


def _incident_for(result: PipelineResult, decision: policy.PolicyDecision) -> tuple[str, str] | None:
    """Decide whether a decision deserves a human's attention."""
    if decision.decision is not Decision.BLOCK:
        return None
    if decision.injection_signals:
        return (
            "injection_attempt",
            "high" if decision.injection_score >= 0.7 else "medium",
        )
    if decision.pii_findings:
        return ("pii_leak_attempt", "high")
    return ("blocked_request", "medium")


def run_request(
    db: Session,
    system: AISystem | None,
    messages: list[dict],
    actor: str = "unknown",
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.2,
    log: bool = True,
) -> PipelineResult:
    """Screen a request, forward it if allowed, and record what happened."""
    request_id = audit_service.new_request_id()
    overhead_start = time.perf_counter()

    # The text subject to screening is everything the caller supplied.
    prompt_text = "\n".join(m.get("content", "") for m in messages)

    rules = list(system.policy_rules) if system is not None else []
    decision = policy.evaluate(system, prompt_text, rules)

    gateway_overhead_ms = (time.perf_counter() - overhead_start) * 1000

    result = PipelineResult(
        request_id=request_id,
        decision=decision.decision,
        reasons=decision.reasons,
        content=None,
        redacted_prompt=decision.redacted_text,
        pii_findings=[f.as_dict() for f in decision.pii_findings],
        injection_score=decision.injection_score,
        gateway_overhead_ms=round(gateway_overhead_ms, 3),
    )

    if decision.decision is not Decision.BLOCK:
        # Forward the redacted text, never the original.
        forwarded = _rewrite_messages(messages, decision)
        completion = llm.complete(
            forwarded,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        result.content = completion.content
        result.model = completion.model
        result.prompt_tokens = completion.prompt_tokens
        result.completion_tokens = completion.completion_tokens
        result.cost_usd = completion.cost_usd
        result.latency_ms = completion.latency_ms

    if log and system is not None:
        entry = AuditLog(
            request_id=request_id,
            system_id=system.id,
            actor=actor,
            model=result.model or "",
            decision=result.decision,
            decision_reasons=result.reasons,
            prompt_chars=len(prompt_text),
            response_chars=len(result.content or ""),
            pii_findings=result.pii_findings,
            injection_score=result.injection_score,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            cost_usd=result.cost_usd,
            latency_ms=result.latency_ms,
            gateway_overhead_ms=result.gateway_overhead_ms,
        )
        entry = audit_service.record(db, entry)
        result.audit_log_id = entry.id

        incident = _incident_for(result, decision)
        if incident is not None:
            kind, severity = incident
            db.add(
                Incident(
                    system_id=system.id,
                    audit_log_id=entry.id,
                    kind=kind,
                    severity=severity,
                    summary=" ".join(result.reasons)[:1000],
                )
            )
            db.commit()

    return result


def _rewrite_messages(
    messages: list[dict], decision: policy.PolicyDecision
) -> list[dict]:
    """Apply redaction per message rather than to the joined text."""
    from app.governance import injection, pii
    from app.config import settings

    if decision.decision is not Decision.REDACT:
        return [dict(m) for m in messages]

    rewritten: list[dict] = []
    for message in messages:
        text = injection.strip_hidden_characters(message.get("content", ""))
        findings = pii.detect(text, min_confidence=settings.pii_min_confidence)
        rewritten.append(
            {**message, "content": pii.redact(text, findings) if findings else text}
        )
    return rewritten
