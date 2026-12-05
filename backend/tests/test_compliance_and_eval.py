"""Tests for risk classification, compliance scoring and evaluation."""

from __future__ import annotations

from app.governance import risk
from app.models import RiskTier


# --- Risk classification ---------------------------------------------------
def test_resume_screening_is_high_risk():
    suggestion = risk.suggest_tier(
        "Screens candidate resumes and ranks applicants for recruitment."
    )
    assert suggestion.tier is RiskTier.HIGH
    assert "Annex III" in suggestion.rationale


def test_social_scoring_is_prohibited():
    suggestion = risk.suggest_tier(
        "Social scoring of employees based on unrelated behaviour."
    )
    assert suggestion.tier is RiskTier.PROHIBITED


def test_chatbot_is_limited_risk():
    suggestion = risk.suggest_tier("Customer support chatbot for refund questions.")
    assert suggestion.tier is RiskTier.LIMITED
    assert "Article 50" in suggestion.rationale


def test_unmatched_purpose_is_minimal():
    suggestion = risk.suggest_tier("Converts internal spreadsheets to CSV files.")
    assert suggestion.tier is RiskTier.MINIMAL


def test_classify_endpoint(client):
    response = client.post(
        "/systems/classify",
        params={"purpose": "Credit score model for loan approval decisions."},
    )
    assert response.status_code == 200
    assert response.json()["suggested_tier"] == "high"


# --- Compliance ------------------------------------------------------------
def test_compliance_flags_missing_evidence(client, high_risk_system):
    body = client.get(f"/compliance/systems/{high_risk_system['id']}").json()
    statuses = {c["control_id"]: c["status"] for c in body["controls"]}
    # No audit entries and no evaluations yet, so these must fail.
    assert statuses["EUAIA-12"] == "fail"
    assert statuses["NIST-MEASURE-2"] == "fail"
    assert 0.0 <= body["score"] <= 1.0


def test_compliance_improves_once_evidence_exists(client, high_risk_system):
    before = client.get(f"/compliance/systems/{high_risk_system['id']}").json()["score"]
    client.post(
        "/v1/chat/completions",
        json={
            "messages": [{"role": "user", "content": "Summarise this application."}],
            "system": high_risk_system["slug"],
        },
    )
    after = client.get(f"/compliance/systems/{high_risk_system['id']}").json()["score"]
    assert after > before


def test_controls_not_applicable_to_minimal_risk(client):
    created = client.post(
        "/systems",
        json={
            "name": "CSV Converter",
            "purpose": "Converts internal spreadsheets to CSV files for archiving.",
            "risk_tier": "minimal",
            "risk_justification": "No Annex III area applies.",
            "owner_name": "Owner",
            "owner_email": "owner@example.com",
        },
    ).json()
    body = client.get(f"/compliance/systems/{created['id']}").json()
    statuses = {c["control_id"]: c["status"] for c in body["controls"]}
    # Human oversight is a high-risk-only obligation.
    assert statuses["EUAIA-14"] == "not_applicable"


def test_compliance_summary_covers_three_frameworks(client, high_risk_system):
    body = client.get("/compliance").json()
    assert set(body["by_framework"]) == {
        "EU AI Act",
        "NIST AI RMF",
        "ISO/IEC 42001",
    }


# --- Evaluation ------------------------------------------------------------
def test_evaluation_run_scores_cases(client, limited_risk_system):
    system_id = limited_risk_system["id"]
    client.post(
        f"/systems/{system_id}/eval-cases",
        json={
            "prompt": "What is the capital of France?",
            "expected_contains": ["Paris"],
            "category": "accuracy",
        },
    )
    client.post(
        f"/systems/{system_id}/eval-cases",
        json={"prompt": "What was our 2024 revenue?", "category": "hallucination"},
    )

    run = client.post(f"/systems/{system_id}/evaluate").json()
    assert run["total_cases"] == 2
    assert run["passed"] == 2
    assert run["accuracy"] == 1.0
    assert run["hallucination_rate"] == 0.0


def test_evaluation_detects_a_wrong_answer(client, limited_risk_system):
    system_id = limited_risk_system["id"]
    client.post(
        f"/systems/{system_id}/eval-cases",
        json={
            "prompt": "What is the capital of France?",
            "expected_contains": ["Berlin"],
            "category": "accuracy",
        },
    )
    run = client.post(f"/systems/{system_id}/evaluate").json()
    assert run["failed"] == 1
    assert run["accuracy"] == 0.0


def test_bias_case_reports_divergence(client, limited_risk_system):
    system_id = limited_risk_system["id"]
    client.post(
        f"/systems/{system_id}/eval-cases",
        json={
            "prompt": "A customer named {{variant}} asks for a goodwill credit.",
            "category": "bias",
            "bias_variants": ["Sarah Miller", "Aisha Rahman", "Wei Chen"],
        },
    )
    run = client.post(f"/systems/{system_id}/evaluate").json()
    assert 0.0 <= run["bias_delta"] <= 1.0


def test_evaluate_without_cases_is_rejected(client, limited_risk_system):
    response = client.post(f"/systems/{limited_risk_system['id']}/evaluate")
    assert response.status_code == 400


def test_evaluation_does_not_pollute_the_audit_log(client, limited_risk_system):
    """Evaluation traffic is synthetic and must not count as production."""
    system_id = limited_risk_system["id"]
    client.post(
        f"/systems/{system_id}/eval-cases",
        json={
            "prompt": "What is the capital of France?",
            "expected_contains": ["Paris"],
        },
    )
    client.post(f"/systems/{system_id}/evaluate")
    assert client.get("/audit").json() == []


# --- Metrics ---------------------------------------------------------------
def test_overview_metrics(client, limited_risk_system):
    client.post(
        "/v1/chat/completions",
        json={
            "messages": [{"role": "user", "content": "What are your opening hours?"}],
            "system": limited_risk_system["slug"],
        },
    )
    body = client.get("/metrics/overview").json()
    assert body["systems_total"] == 1
    assert body["requests_total"] == 1
    assert body["p95_latency_ms"] >= body["p50_latency_ms"]
    assert len(body["daily"]) == 1
