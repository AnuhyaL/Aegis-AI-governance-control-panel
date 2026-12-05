"""Dashboard metrics.

Latency is reported as p50 and p95, never as a mean. A mean hides the slow
tail, and the slow tail is what users notice. Gateway overhead is reported
separately from total latency so the cost of governance is visible on its own.
"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AISystem,
    AuditLog,
    Decision,
    Incident,
    IncidentStatus,
    RiskTier,
)
from app.schemas import (
    DailyPoint,
    IncidentOut,
    IncidentUpdate,
    OverviewMetrics,
    TeamSpend,
    TierCount,
)

router = APIRouter(tags=["metrics"])


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return round(ordered[index], 2)


@router.get("/metrics/overview", response_model=OverviewMetrics)
def overview(db: Session = Depends(get_db), days: int = Query(default=14, le=180)):
    systems = list(db.execute(select(AISystem)).scalars().all())
    logs = list(db.execute(select(AuditLog)).scalars().all())

    tier_counts: dict[RiskTier, int] = defaultdict(int)
    for system in systems:
        tier_counts[system.risk_tier] += 1

    latencies = [log.latency_ms for log in logs if log.latency_ms]
    overheads = [log.gateway_overhead_ms for log in logs if log.gateway_overhead_ms]

    team_by_system = {s.id: (s.team or "unassigned") for s in systems}
    spend: dict[str, list[float]] = defaultdict(lambda: [0.0, 0])
    for log in logs:
        bucket = spend[team_by_system.get(log.system_id, "unassigned")]
        bucket[0] += log.cost_usd or 0.0
        bucket[1] += 1

    daily: dict[str, dict[str, float]] = defaultdict(
        lambda: {"requests": 0, "blocked": 0, "redacted": 0, "cost_usd": 0.0}
    )
    for log in logs:
        key = log.created_at.date().isoformat()
        entry = daily[key]
        entry["requests"] += 1
        entry["cost_usd"] += log.cost_usd or 0.0
        if log.decision is Decision.BLOCK:
            entry["blocked"] += 1
        elif log.decision is Decision.REDACT:
            entry["redacted"] += 1

    ordered_days = sorted(daily.keys())[-days:]

    open_incidents = (
        db.execute(
            select(func.count(Incident.id)).where(
                Incident.status != IncidentStatus.RESOLVED
            )
        ).scalar_one()
        or 0
    )

    return OverviewMetrics(
        systems_total=len(systems),
        systems_deployed=sum(1 for s in systems if s.deployed),
        systems_by_tier=[
            TierCount(tier=tier, count=tier_counts.get(tier, 0)) for tier in RiskTier
        ],
        requests_total=len(logs),
        requests_blocked=sum(1 for log in logs if log.decision is Decision.BLOCK),
        requests_redacted=sum(1 for log in logs if log.decision is Decision.REDACT),
        pii_findings_total=sum(log.pii_count or 0 for log in logs),
        cost_usd_total=round(sum(log.cost_usd or 0.0 for log in logs), 6),
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        p50_gateway_overhead_ms=percentile(overheads, 50),
        p95_gateway_overhead_ms=percentile(overheads, 95),
        open_incidents=open_incidents,
        spend_by_team=[
            TeamSpend(team=team, cost_usd=round(values[0], 6), requests=int(values[1]))
            for team, values in sorted(spend.items())
        ],
        daily=[
            DailyPoint(
                date=day,
                requests=int(daily[day]["requests"]),
                blocked=int(daily[day]["blocked"]),
                redacted=int(daily[day]["redacted"]),
                cost_usd=round(daily[day]["cost_usd"], 6),
            )
            for day in ordered_days
        ],
    )


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(
    db: Session = Depends(get_db),
    status: IncidentStatus | None = Query(default=None),
    system_id: int | None = Query(default=None),
    limit: int = Query(default=100, le=500),
) -> list[Incident]:
    stmt = select(Incident).order_by(Incident.id.desc()).limit(limit)
    if status is not None:
        stmt = stmt.where(Incident.status == status)
    if system_id is not None:
        stmt = stmt.where(Incident.system_id == system_id)
    return list(db.execute(stmt).scalars().all())


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
def update_incident(
    incident_id: int, payload: IncidentUpdate, db: Session = Depends(get_db)
) -> Incident:
    from datetime import datetime, timezone

    from fastapi import HTTPException

    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    incident.status = payload.status
    incident.resolved_at = (
        datetime.now(timezone.utc)
        if payload.status is IncidentStatus.RESOLVED
        else None
    )
    db.commit()
    db.refresh(incident)
    return incident
