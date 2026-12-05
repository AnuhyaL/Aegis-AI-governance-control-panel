"""Append-only, hash-chained audit logging.

Each entry stores the SHA-256 hash of the previous entry together with a hash
of its own fields. Changing or deleting a historical row therefore breaks the
chain from that point on, and `verify_chain()` reports where.

This is tamper *evidence*, not tamper *proofing*: anyone with write access to
the database could recompute the whole chain. Saying so plainly is part of the
design - the README lists append-only storage and external anchoring as the
next step.

Two deliberate omissions: prompt and response text are never written to the
log, only their lengths and the findings. An audit trail that copies the
sensitive data it is meant to protect doubles the problem.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Decision

GENESIS_HASH = "0" * 64


def new_request_id() -> str:
    return uuid.uuid4().hex[:24]


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _canonical_timestamp(value: object) -> str:
    """Normalise a timestamp so the hash survives a database round trip.

    SQLite returns naive datetimes, Postgres returns aware ones, and
    `isoformat()` differs between the two. Everything is stored in UTC, so a
    naive value is treated as UTC and both are formatted identically.
    """
    if isinstance(value, datetime):
        moment = (
            value.astimezone(timezone.utc)
            if value.tzinfo is not None
            else value.replace(tzinfo=timezone.utc)
        )
        return moment.strftime("%Y-%m-%dT%H:%M:%S.%f")
    return str(value)


def compute_entry_hash(entry: AuditLog, prev_hash: str) -> str:
    payload = {
        "request_id": entry.request_id,
        "system_id": entry.system_id,
        "created_at": _canonical_timestamp(entry.created_at),
        "actor": entry.actor,
        "model": entry.model,
        "decision": entry.decision.value
        if isinstance(entry.decision, Decision)
        else str(entry.decision),
        "decision_reasons": entry.decision_reasons,
        "prompt_chars": entry.prompt_chars,
        "response_chars": entry.response_chars,
        "pii_findings": entry.pii_findings,
        "injection_score": entry.injection_score,
        "prompt_tokens": entry.prompt_tokens,
        "completion_tokens": entry.completion_tokens,
        "cost_usd": entry.cost_usd,
        "prev_hash": prev_hash,
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def latest_hash(db: Session) -> str:
    row = db.execute(
        select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)
    ).scalar_one_or_none()
    return row or GENESIS_HASH


def record(db: Session, entry: AuditLog) -> AuditLog:
    """Append an entry, linking it to the current head of the chain."""
    prev = latest_hash(db)
    entry.prev_hash = prev
    if entry.created_at is None:
        from app.models import utcnow

        entry.created_at = utcnow()
    entry.pii_count = len(entry.pii_findings or [])
    entry.entry_hash = compute_entry_hash(entry, prev)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def verify_chain(db: Session) -> tuple[bool, int, int | None, str]:
    """Walk the whole chain and report the first inconsistency."""
    entries = db.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()
    expected_prev = GENESIS_HASH

    for index, entry in enumerate(entries, start=1):
        if entry.prev_hash != expected_prev:
            return (
                False,
                index,
                entry.id,
                f"Entry {entry.id} points at previous hash "
                f"{entry.prev_hash[:12]}... but the chain head at that point was "
                f"{expected_prev[:12]}...",
            )
        recomputed = compute_entry_hash(entry, entry.prev_hash)
        if recomputed != entry.entry_hash:
            return (
                False,
                index,
                entry.id,
                f"Entry {entry.id} has been modified since it was written: its "
                f"stored hash does not match its contents.",
            )
        expected_prev = entry.entry_hash

    return (
        True,
        len(entries),
        None,
        f"All {len(entries)} audit entries verified; chain is intact.",
    )
