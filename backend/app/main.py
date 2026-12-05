"""FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import settings
from app.database import init_db
from app.routers import audit, compliance, evaluations, gateway, inventory, metrics
from app.services import llm

DESCRIPTION = """
Aegis is an AI governance control plane.

Every AI request in the organisation passes through one checkpoint, which:

* identifies which registered AI system is calling, and at what risk tier
* masks personal data before the request leaves the boundary
* detects prompt-injection attempts and blocks them where the tier requires
* writes a hash-chained audit record of what happened and why
* feeds a compliance view mapped to the EU AI Act, NIST AI RMF and ISO/IEC 42001

**Not legal advice.** The control checks map onto published requirements; a
passing score is engineering evidence, not a compliance certificate.
"""

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Aegis - AI Governance Control Plane",
    description=DESCRIPTION,
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(inventory.router)
app.include_router(gateway.router)
app.include_router(audit.router)
app.include_router(evaluations.router)
app.include_router(metrics.router)
app.include_router(compliance.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "llm_mode": llm.mode(),
        "environment": settings.environment,
    }


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "name": "Aegis",
        "docs": "/docs",
        "health": "/health",
        "gateway": "/v1/chat/completions",
    }
