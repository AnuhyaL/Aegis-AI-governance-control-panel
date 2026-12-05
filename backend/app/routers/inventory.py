"""AI inventory endpoints."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.governance import risk
from app.models import AISystem, RiskTier
from app.schemas import (
    AISystemCreate,
    AISystemOut,
    AISystemUpdate,
    RiskSuggestion,
)

router = APIRouter(prefix="/systems", tags=["inventory"])


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:80] or "system"


def get_system_or_404(db: Session, system_id: int) -> AISystem:
    system = db.get(AISystem, system_id)
    if system is None:
        raise HTTPException(status_code=404, detail="AI system not found")
    return system


@router.get("", response_model=list[AISystemOut])
def list_systems(
    db: Session = Depends(get_db),
    risk_tier: RiskTier | None = Query(default=None),
    deployed: bool | None = Query(default=None),
    search: str | None = Query(default=None),
) -> list[AISystem]:
    stmt = select(AISystem).order_by(AISystem.id)
    if risk_tier is not None:
        stmt = stmt.where(AISystem.risk_tier == risk_tier)
    if deployed is not None:
        stmt = stmt.where(AISystem.deployed == deployed)
    if search:
        like = f"%{search.lower()}%"
        stmt = stmt.where(
            (AISystem.name.ilike(like))
            | (AISystem.purpose.ilike(like))
            | (AISystem.team.ilike(like))
        )
    return list(db.execute(stmt).scalars().all())


@router.post("", response_model=AISystemOut, status_code=201)
def create_system(
    payload: AISystemCreate, db: Session = Depends(get_db)
) -> AISystem:
    slug = payload.slug or slugify(payload.name)
    if db.execute(
        select(AISystem).where(AISystem.slug == slug)
    ).scalars().first():
        raise HTTPException(
            status_code=409, detail=f"A system with slug '{slug}' already exists"
        )

    data = payload.model_dump(exclude={"slug"})
    system = AISystem(slug=slug, **data)

    # If no justification was supplied, record how the tier was arrived at.
    if not system.risk_justification:
        suggestion = risk.suggest_tier(system.purpose, system.description)
        system.risk_justification = suggestion.rationale

    db.add(system)
    db.commit()
    db.refresh(system)
    return system


@router.get("/{system_id}", response_model=AISystemOut)
def get_system(system_id: int, db: Session = Depends(get_db)) -> AISystem:
    return get_system_or_404(db, system_id)


@router.patch("/{system_id}", response_model=AISystemOut)
def update_system(
    system_id: int, payload: AISystemUpdate, db: Session = Depends(get_db)
) -> AISystem:
    system = get_system_or_404(db, system_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(system, field, value)
    db.commit()
    db.refresh(system)
    return system


@router.delete("/{system_id}", status_code=204)
def delete_system(system_id: int, db: Session = Depends(get_db)) -> None:
    system = get_system_or_404(db, system_id)
    db.delete(system)
    db.commit()


@router.post("/classify", response_model=RiskSuggestion)
def classify(purpose: str, description: str = "") -> RiskSuggestion:
    """Suggest a risk tier from a plain-language purpose.

    The suggestion is traceable to an EU AI Act category, and a human still
    confirms it on the system record.
    """
    suggestion = risk.suggest_tier(purpose, description)
    return RiskSuggestion(
        suggested_tier=suggestion.tier,
        matched_category=suggestion.category,
        rationale=suggestion.rationale,
    )
