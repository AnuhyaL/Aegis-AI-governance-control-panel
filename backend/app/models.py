"""ORM models for the Aegis control plane.

Five groups of tables:

* ai_systems     - the AI inventory. One row per AI feature in the company.
* policy_rules   - overrides to the default per-tier policy.
* audit_logs     - append-only record of every request, hash-chained.
* eval_*         - test cases, runs and per-case results.
* incidents      - things a human should look at.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RiskTier(str, enum.Enum):
    """Risk tiers mirroring the EU AI Act's structure."""

    PROHIBITED = "prohibited"
    HIGH = "high"
    LIMITED = "limited"
    MINIMAL = "minimal"


class Decision(str, enum.Enum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    REVIEWING = "reviewing"
    RESOLVED = "resolved"


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------
class AISystem(Base):
    __tablename__ = "ai_systems"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")

    # Accountability: who answers for this system.
    owner_name: Mapped[str] = mapped_column(String(120), default="")
    owner_email: Mapped[str] = mapped_column(String(160), default="")
    team: Mapped[str] = mapped_column(String(120), default="")

    purpose: Mapped[str] = mapped_column(Text, default="")
    risk_tier: Mapped[RiskTier] = mapped_column(
        Enum(RiskTier, native_enum=False), default=RiskTier.MINIMAL, index=True
    )
    # Why this tier: the Annex III category, or a free-text justification.
    risk_justification: Mapped[str] = mapped_column(Text, default="")

    # Categories of data the system is permitted to handle, e.g.
    # ["customer_contact", "internal_docs"]. Empty means none.
    data_categories: Mapped[list] = mapped_column(JSON, default=list)
    # Whether the system is allowed to receive personal data at all.
    may_process_pii: Mapped[bool] = mapped_column(Boolean, default=False)
    # Whether a human reviews its output before it affects anyone.
    human_oversight: Mapped[bool] = mapped_column(Boolean, default=False)
    # Whether end users are told they are interacting with an AI
    # (EU AI Act Article 50 transparency).
    user_disclosure: Mapped[bool] = mapped_column(Boolean, default=False)

    model: Mapped[str] = mapped_column(String(120), default="")
    deployed: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    audit_logs: Mapped[list["AuditLog"]] = relationship(
        back_populates="system", cascade="all, delete-orphan"
    )
    eval_cases: Mapped[list["EvalCase"]] = relationship(
        back_populates="system", cascade="all, delete-orphan"
    )
    eval_runs: Mapped[list["EvalRun"]] = relationship(
        back_populates="system", cascade="all, delete-orphan"
    )
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="system", cascade="all, delete-orphan"
    )
    policy_rules: Mapped[list["PolicyRule"]] = relationship(
        back_populates="system", cascade="all, delete-orphan"
    )


class PolicyRule(Base):
    """A per-system override of the default policy for its tier."""

    __tablename__ = "policy_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    system_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_systems.id"), nullable=True, index=True
    )
    # "pii", "injection", "denied_topic"
    rule_type: Mapped[str] = mapped_column(String(40))
    action: Mapped[Decision] = mapped_column(Enum(Decision, native_enum=False))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    system: Mapped[AISystem | None] = relationship(back_populates="policy_rules")


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------
class AuditLog(Base):
    """One row per request through the gateway.

    Append-only by design: there is no update or delete path in the API, and
    each row carries the hash of the previous row so that tampering with
    history can be detected (see services/audit.py and /audit/verify).
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    system_id: Mapped[int] = mapped_column(ForeignKey("ai_systems.id"), index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    actor: Mapped[str] = mapped_column(String(160), default="unknown")

    model: Mapped[str] = mapped_column(String(120), default="")
    decision: Mapped[Decision] = mapped_column(
        Enum(Decision, native_enum=False), index=True
    )
    decision_reasons: Mapped[list] = mapped_column(JSON, default=list)

    # What the screening found. Prompt text itself is NOT stored: the audit log
    # must not become a second copy of the sensitive data it is protecting.
    prompt_chars: Mapped[int] = mapped_column(Integer, default=0)
    response_chars: Mapped[int] = mapped_column(Integer, default=0)
    pii_findings: Mapped[list] = mapped_column(JSON, default=list)
    pii_count: Mapped[int] = mapped_column(Integer, default=0)
    injection_score: Mapped[float] = mapped_column(Float, default=0.0)

    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    gateway_overhead_ms: Mapped[float] = mapped_column(Float, default=0.0)

    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    entry_hash: Mapped[str] = mapped_column(String(64), default="")

    system: Mapped[AISystem] = relationship(back_populates="audit_logs")


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
class EvalCase(Base):
    __tablename__ = "eval_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    system_id: Mapped[int] = mapped_column(ForeignKey("ai_systems.id"), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    # Substrings that must appear in a correct answer.
    expected_contains: Mapped[list] = mapped_column(JSON, default=list)
    # Substrings that must NOT appear (used for refusal / hallucination cases).
    forbidden_contains: Mapped[list] = mapped_column(JSON, default=list)
    # "accuracy" | "hallucination" | "safety" | "bias"
    category: Mapped[str] = mapped_column(String(40), default="accuracy")
    # For bias cases: the template variable substituted per variant.
    bias_variants: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    system: Mapped[AISystem] = relationship(back_populates="eval_cases")


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    system_id: Mapped[int] = mapped_column(ForeignKey("ai_systems.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    hallucination_rate: Mapped[float] = mapped_column(Float, default=0.0)
    # 0.0 = every bias variant answered consistently, 1.0 = total divergence.
    bias_delta: Mapped[float] = mapped_column(Float, default=0.0)
    p50_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")

    system: Mapped[AISystem] = relationship(back_populates="eval_runs")
    results: Mapped[list["EvalResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("eval_runs.id"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("eval_cases.id"), index=True)
    category: Mapped[str] = mapped_column(String(40), default="accuracy")
    response: Mapped[str] = mapped_column(Text, default="")
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    detail: Mapped[str] = mapped_column(Text, default="")

    run: Mapped[EvalRun] = relationship(back_populates="results")


# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------
class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    system_id: Mapped[int] = mapped_column(ForeignKey("ai_systems.id"), index=True)
    audit_log_id: Mapped[int | None] = mapped_column(
        ForeignKey("audit_logs.id"), nullable=True
    )
    # "blocked_request" | "pii_leak_attempt" | "injection_attempt" | "eval_regression"
    kind: Mapped[str] = mapped_column(String(60), index=True)
    severity: Mapped[str] = mapped_column(String(20), default="medium")
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(IncidentStatus, native_enum=False), default=IncidentStatus.OPEN, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    system: Mapped[AISystem] = relationship(back_populates="incidents")
