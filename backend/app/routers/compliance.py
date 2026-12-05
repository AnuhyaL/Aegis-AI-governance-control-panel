"""Compliance endpoints.

The scores are computed from live evidence in the database, not stored. That
is the whole point: a control either has evidence behind it right now or it
does not.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.compliance import controls as catalog
from app.database import get_db
from app.routers.inventory import get_system_or_404
from app.schemas import ComplianceSummary, SystemCompliance

router = APIRouter(prefix="/compliance", tags=["compliance"])


@router.get("", response_model=ComplianceSummary)
def summary(db: Session = Depends(get_db)) -> dict:
    return catalog.summarise(db)


@router.get("/controls")
def list_controls() -> list[dict]:
    """The control catalog itself, with no system attached."""
    return [
        {
            "control_id": control.control_id,
            "framework": control.framework,
            "reference": control.reference,
            "title": control.title,
            "description": control.description,
            "applies_to": [tier.value for tier in control.applies_to] or ["all"],
        }
        for control in catalog.CONTROLS
    ]


@router.get("/systems/{system_id}", response_model=SystemCompliance)
def system_compliance(system_id: int, db: Session = Depends(get_db)) -> dict:
    system = get_system_or_404(db, system_id)
    return catalog.evaluate_system(db, system)
