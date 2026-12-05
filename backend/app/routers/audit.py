"""Audit log endpoints.

Read and verify only. There is deliberately no update or delete route: the
log is append-only, and the only writer is the gateway pipeline.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, Decision
from app.schemas import AuditLogOut, ChainVerification
from app.services import audit as audit_service

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    db: Session = Depends(get_db),
    system_id: int | None = Query(default=None),
    decision: Decision | None = Query(default=None),
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if system_id is not None:
        stmt = stmt.where(AuditLog.system_id == system_id)
    if decision is not None:
        stmt = stmt.where(AuditLog.decision == decision)
    stmt = stmt.limit(limit).offset(offset)
    return list(db.execute(stmt).scalars().all())


@router.get("/verify", response_model=ChainVerification)
def verify(db: Session = Depends(get_db)) -> ChainVerification:
    """Recompute the hash chain and report the first broken link, if any."""
    ok, checked, broken_id, message = audit_service.verify_chain(db)
    return ChainVerification(
        ok=ok,
        entries_checked=checked,
        first_broken_id=broken_id,
        message=message,
    )
