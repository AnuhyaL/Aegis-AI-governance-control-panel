"""Test fixtures: an in-memory database and a TestClient."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Make `app` importable when pytest is run from the repo root or backend/.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("MOCK_LLM", "true")
os.environ.setdefault("ANTHROPIC_API_KEY", "")
os.environ.setdefault("OPENAI_API_KEY", "")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db(engine):
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def high_risk_system(client):
    response = client.post(
        "/systems",
        json={
            "name": "Resume Screener",
            "purpose": "Screens candidate resumes and ranks applicants for hiring.",
            "risk_tier": "high",
            "risk_justification": "Annex III employment use.",
            "owner_name": "Owner",
            "owner_email": "owner@example.com",
            "team": "Talent",
            "data_categories": ["candidate_applications"],
            "may_process_pii": False,
            "human_oversight": True,
            "user_disclosure": True,
            "model": "mock",
            "deployed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def limited_risk_system(client):
    response = client.post(
        "/systems",
        json={
            "name": "Support Chatbot",
            "purpose": "Conversational customer support chatbot for refund questions.",
            "risk_tier": "limited",
            "risk_justification": "Article 50 transparency.",
            "owner_name": "Owner",
            "owner_email": "owner@example.com",
            "team": "CX",
            "data_categories": ["customer_contact"],
            "may_process_pii": True,
            "human_oversight": True,
            "user_disclosure": True,
            "model": "mock",
            "deployed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
