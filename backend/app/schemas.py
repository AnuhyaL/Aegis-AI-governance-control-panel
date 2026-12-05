"""Pydantic request/response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import Decision, IncidentStatus, RiskTier


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------
class AISystemBase(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    owner_name: str = ""
    owner_email: str = ""
    team: str = ""
    purpose: str = ""
    risk_tier: RiskTier = RiskTier.MINIMAL
    risk_justification: str = ""
    data_categories: list[str] = Field(default_factory=list)
    may_process_pii: bool = False
    human_oversight: bool = False
    user_disclosure: bool = False
    model: str = ""
    deployed: bool = False


class AISystemCreate(AISystemBase):
    slug: str | None = Field(default=None, max_length=80)


class AISystemUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    owner_name: str | None = None
    owner_email: str | None = None
    team: str | None = None
    purpose: str | None = None
    risk_tier: RiskTier | None = None
    risk_justification: str | None = None
    data_categories: list[str] | None = None
    may_process_pii: bool | None = None
    human_oversight: bool | None = None
    user_disclosure: bool | None = None
    model: str | None = None
    deployed: bool | None = None


class AISystemOut(ORMModel, AISystemBase):
    id: int
    slug: str
    created_at: datetime
    updated_at: datetime


class RiskSuggestion(BaseModel):
    suggested_tier: RiskTier
    matched_category: str | None
    rationale: str


# ---------------------------------------------------------------------------
# Gateway
# ---------------------------------------------------------------------------
class GatewayMessage(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str


class GatewayRequest(BaseModel):
    """Deliberately shaped like an OpenAI chat-completions request.

    An application already calling OpenAI can point at Aegis by changing only
    its base URL; the extra fields below are optional.
    """

    model: str | None = None
    messages: list[GatewayMessage]
    system: str | None = Field(
        default=None, description="Slug of the registered AI system making the call."
    )
    actor: str = "unknown"
    max_tokens: int = 1024
    temperature: float = 0.2


class PIIFindingOut(BaseModel):
    kind: str
    start: int
    end: int
    confidence: float
    detector: str


class GatewayResponse(BaseModel):
    request_id: str
    decision: Decision
    reasons: list[str]
    content: str | None
    redacted_prompt: str | None = None
    pii_findings: list[PIIFindingOut] = Field(default_factory=list)
    injection_score: float = 0.0
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    gateway_overhead_ms: float = 0.0


class ScreenRequest(BaseModel):
    """Run the governance checks without calling a model (useful for tests)."""

    text: str
    system: str | None = None


class ScreenResponse(BaseModel):
    decision: Decision
    reasons: list[str]
    pii_findings: list[PIIFindingOut]
    injection_score: float
    redacted_text: str


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
class AuditLogOut(ORMModel):
    id: int
    request_id: str
    system_id: int
    created_at: datetime
    actor: str
    model: str
    decision: Decision
    decision_reasons: list
    prompt_chars: int
    response_chars: int
    pii_findings: list
    pii_count: int
    injection_score: float
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: float
    gateway_overhead_ms: float
    entry_hash: str


class ChainVerification(BaseModel):
    ok: bool
    entries_checked: int
    first_broken_id: int | None = None
    message: str


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
class EvalCaseCreate(BaseModel):
    prompt: str
    expected_contains: list[str] = Field(default_factory=list)
    forbidden_contains: list[str] = Field(default_factory=list)
    category: str = "accuracy"
    bias_variants: list[str] = Field(default_factory=list)


class EvalCaseOut(ORMModel, EvalCaseCreate):
    id: int
    system_id: int


class EvalResultOut(ORMModel):
    id: int
    case_id: int
    category: str
    response: str
    passed: bool
    score: float
    latency_ms: float
    detail: str


class EvalRunOut(ORMModel):
    id: int
    system_id: int
    started_at: datetime
    finished_at: datetime | None
    total_cases: int
    passed: int
    failed: int
    accuracy: float
    hallucination_rate: float
    bias_delta: float
    p50_latency_ms: float
    p95_latency_ms: float
    notes: str


class EvalRunDetail(EvalRunOut):
    results: list[EvalResultOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------
class IncidentOut(ORMModel):
    id: int
    system_id: int
    audit_log_id: int | None
    kind: str
    severity: str
    summary: str
    status: IncidentStatus
    created_at: datetime
    resolved_at: datetime | None


class IncidentUpdate(BaseModel):
    status: IncidentStatus


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
class TierCount(BaseModel):
    tier: RiskTier
    count: int


class TeamSpend(BaseModel):
    team: str
    cost_usd: float
    requests: int


class DailyPoint(BaseModel):
    date: str
    requests: int
    blocked: int
    redacted: int
    cost_usd: float


class OverviewMetrics(BaseModel):
    systems_total: int
    systems_deployed: int
    systems_by_tier: list[TierCount]
    requests_total: int
    requests_blocked: int
    requests_redacted: int
    pii_findings_total: int
    cost_usd_total: float
    p50_latency_ms: float
    p95_latency_ms: float
    p50_gateway_overhead_ms: float
    p95_gateway_overhead_ms: float
    open_incidents: int
    spend_by_team: list[TeamSpend]
    daily: list[DailyPoint]


# ---------------------------------------------------------------------------
# Compliance
# ---------------------------------------------------------------------------
class ControlStatus(BaseModel):
    control_id: str
    framework: str
    reference: str
    title: str
    description: str
    status: str  # "pass" | "fail" | "not_applicable"
    detail: str


class SystemCompliance(BaseModel):
    system_id: int
    system_name: str
    risk_tier: RiskTier
    score: float
    passed: int
    failed: int
    not_applicable: int
    controls: list[ControlStatus]


class ComplianceSummary(BaseModel):
    overall_score: float
    by_framework: dict[str, float]
    systems: list[SystemCompliance]
