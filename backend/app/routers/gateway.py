"""The gateway: every AI request enters here.

`POST /v1/chat/completions` is shaped like the OpenAI chat-completions API so
an existing application can route through Aegis by changing its base URL and
nothing else. The `X-Aegis-System` header (or a `system` field in the body)
names the registered system making the call; an unregistered caller is
screened as high-risk rather than waved through.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.governance import policy
from app.models import AISystem, Decision
from app.schemas import (
    GatewayRequest,
    GatewayResponse,
    PIIFindingOut,
    ScreenRequest,
    ScreenResponse,
)
from app.services import llm
from app.services.pipeline import run_request

router = APIRouter(tags=["gateway"])


def _resolve_system(
    db: Session, slug: str | None, header_slug: str | None
) -> AISystem | None:
    chosen = header_slug or slug
    if not chosen:
        return None
    return (
        db.execute(select(AISystem).where(AISystem.slug == chosen)).scalars().first()
    )


@router.post("/v1/chat/completions", response_model=GatewayResponse)
def chat_completions(
    payload: GatewayRequest,
    db: Session = Depends(get_db),
    x_aegis_system: str | None = Header(default=None, alias="X-Aegis-System"),
    x_aegis_actor: str | None = Header(default=None, alias="X-Aegis-Actor"),
) -> GatewayResponse:
    if not payload.messages:
        raise HTTPException(status_code=422, detail="messages must not be empty")

    system = _resolve_system(db, payload.system, x_aegis_system)
    actor = x_aegis_actor or payload.actor

    result = run_request(
        db,
        system,
        [m.model_dump() for m in payload.messages],
        actor=actor,
        model=payload.model,
        max_tokens=payload.max_tokens,
        temperature=payload.temperature,
    )

    return GatewayResponse(
        request_id=result.request_id,
        decision=result.decision,
        reasons=result.reasons,
        content=result.content,
        redacted_prompt=result.redacted_prompt
        if result.decision is Decision.REDACT
        else None,
        pii_findings=[PIIFindingOut(**f) for f in result.pii_findings],
        injection_score=result.injection_score,
        model=result.model,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        cost_usd=result.cost_usd,
        latency_ms=result.latency_ms,
        gateway_overhead_ms=result.gateway_overhead_ms,
    )


@router.post("/screen", response_model=ScreenResponse)
def screen(payload: ScreenRequest, db: Session = Depends(get_db)) -> ScreenResponse:
    """Run the governance checks without calling a model.

    Useful for testing policy changes, and for showing the screening layer on
    its own in a demo.
    """
    system = _resolve_system(db, payload.system, None)
    rules = list(system.policy_rules) if system is not None else []
    decision = policy.evaluate(system, payload.text, rules)
    return ScreenResponse(
        decision=decision.decision,
        reasons=decision.reasons,
        pii_findings=[PIIFindingOut(**f.as_dict()) for f in decision.pii_findings],
        injection_score=decision.injection_score,
        redacted_text=decision.redacted_text,
    )


@router.get("/gateway/status")
def gateway_status() -> dict:
    from app.governance.pii import DETECTOR_NOTE, active_detector_name

    return {
        "llm_mode": llm.mode(),
        "default_model": settings.default_model,
        "pii_detector": active_detector_name(),
        "pii_detector_note": DETECTOR_NOTE,
        "injection_thresholds": {
            "high": settings.injection_block_high,
            "limited": settings.injection_block_limited,
            "minimal": settings.injection_block_minimal,
        },
    }
