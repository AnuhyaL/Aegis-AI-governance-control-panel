"""Evaluation endpoints: test cases, runs and results."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import EvalCase, EvalRun
from app.routers.inventory import get_system_or_404
from app.schemas import EvalCaseCreate, EvalCaseOut, EvalRunDetail, EvalRunOut
from app.services.evaluator import run_evaluation

router = APIRouter(tags=["evaluation"])


@router.get("/systems/{system_id}/eval-cases", response_model=list[EvalCaseOut])
def list_cases(system_id: int, db: Session = Depends(get_db)) -> list[EvalCase]:
    get_system_or_404(db, system_id)
    return list(
        db.execute(select(EvalCase).where(EvalCase.system_id == system_id))
        .scalars()
        .all()
    )


@router.post(
    "/systems/{system_id}/eval-cases", response_model=EvalCaseOut, status_code=201
)
def create_case(
    system_id: int, payload: EvalCaseCreate, db: Session = Depends(get_db)
) -> EvalCase:
    get_system_or_404(db, system_id)
    case = EvalCase(system_id=system_id, **payload.model_dump())
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.delete("/eval-cases/{case_id}", status_code=204)
def delete_case(case_id: int, db: Session = Depends(get_db)) -> None:
    case = db.get(EvalCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Evaluation case not found")
    db.delete(case)
    db.commit()


@router.post("/systems/{system_id}/evaluate", response_model=EvalRunOut)
def evaluate(
    system_id: int, note: str = "", db: Session = Depends(get_db)
) -> EvalRun:
    """Run the full evaluation suite for one system, synchronously."""
    system = get_system_or_404(db, system_id)
    cases = db.execute(
        select(EvalCase).where(EvalCase.system_id == system_id)
    ).scalars().all()
    if not cases:
        raise HTTPException(
            status_code=400,
            detail="This system has no evaluation cases. Add cases before running.",
        )
    return run_evaluation(db, system, note=note)


@router.get("/eval-runs", response_model=list[EvalRunOut])
def list_runs(
    db: Session = Depends(get_db),
    system_id: int | None = Query(default=None),
    limit: int = Query(default=50, le=500),
) -> list[EvalRun]:
    stmt = select(EvalRun).order_by(EvalRun.id.desc()).limit(limit)
    if system_id is not None:
        stmt = stmt.where(EvalRun.system_id == system_id)
    return list(db.execute(stmt).scalars().all())


@router.get("/eval-runs/{run_id}", response_model=EvalRunDetail)
def get_run(run_id: int, db: Session = Depends(get_db)) -> EvalRun:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return run
