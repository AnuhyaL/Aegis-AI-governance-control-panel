"""Control catalog and per-system scoring.

Each control is a question that can be answered from data Aegis already holds,
which is the point: a compliance view built from live evidence rather than
from a spreadsheet somebody updated last quarter.

The three frameworks cover different ground and are deliberately kept
separate in the output:

* EU AI Act (Regulation (EU) 2024/1689) - binding law where it applies.
  Obligations arrive in stages: prohibited practices applied from 2 Feb 2025,
  general-purpose model rules from 2 Aug 2025, Article 50 transparency from
  2 Aug 2026, and standalone high-risk obligations from 2 Dec 2027 (embedded
  high-risk systems from 2 Aug 2028).
* NIST AI RMF - voluntary US framework, organised into Govern, Map, Measure
  and Manage functions.
* ISO/IEC 42001 - certifiable AI management system standard.

Nothing here is legal advice, and a green score is not a compliance
certificate: these are engineering checks that map onto published
requirements. The README says the same thing, on purpose.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AISystem, AuditLog, EvalCase, EvalRun, Incident, IncidentStatus, RiskTier

PASS = "pass"
FAIL = "fail"
NOT_APPLICABLE = "not_applicable"


@dataclass
class Control:
    control_id: str
    framework: str
    reference: str
    title: str
    description: str
    # Tiers the control applies to; empty means all tiers.
    applies_to: tuple[RiskTier, ...]
    check: Callable[["Evidence"], tuple[str, str]]


@dataclass
class Evidence:
    """Everything the checks are allowed to look at."""

    system: AISystem
    audit_entries: int
    eval_cases: int
    last_run: EvalRun | None
    open_incidents: int
    unresolved_high_incidents: int

    @property
    def last_run_age_days(self) -> float | None:
        if self.last_run is None or self.last_run.started_at is None:
            return None
        started = self.last_run.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - started).total_seconds() / 86400


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def _check_owner(e: Evidence) -> tuple[str, str]:
    if e.system.owner_email and e.system.owner_name:
        return PASS, f"Accountable owner recorded: {e.system.owner_name}."
    return FAIL, "No accountable owner recorded for this system."


def _check_classified(e: Evidence) -> tuple[str, str]:
    if e.system.risk_justification.strip():
        return PASS, "Risk tier recorded with a written justification."
    return FAIL, (
        f"Risk tier is '{e.system.risk_tier.value}' but no justification is "
        f"recorded, so the classification is not traceable."
    )


def _check_purpose(e: Evidence) -> tuple[str, str]:
    if len(e.system.purpose.strip()) >= 20:
        return PASS, "Intended purpose documented."
    return FAIL, "Intended purpose is missing or too thin to be meaningful."


def _check_data_categories(e: Evidence) -> tuple[str, str]:
    if e.system.data_categories:
        return PASS, (
            f"Data categories declared: {', '.join(e.system.data_categories)}."
        )
    return FAIL, "No data categories declared, so data governance is unverifiable."


def _check_human_oversight(e: Evidence) -> tuple[str, str]:
    if e.system.human_oversight:
        return PASS, "Human oversight recorded for this system."
    return FAIL, (
        "No human oversight recorded. Article 14 requires high-risk systems to "
        "be designed so a person can oversee and intervene."
    )


def _check_disclosure(e: Evidence) -> tuple[str, str]:
    if e.system.user_disclosure:
        return PASS, "Users are informed they are interacting with an AI system."
    return FAIL, (
        "Users are not informed they are interacting with an AI system. "
        "Article 50 transparency has applied since 2 August 2026."
    )


def _check_logging(e: Evidence) -> tuple[str, str]:
    if e.audit_entries > 0:
        return PASS, f"{e.audit_entries} audit records captured for this system."
    return FAIL, (
        "No audit records for this system. Article 12 requires automatic "
        "recording of events over the system's lifetime."
    )


def _check_eval_suite(e: Evidence) -> tuple[str, str]:
    if e.eval_cases >= 5:
        return PASS, f"{e.eval_cases} evaluation cases registered."
    if e.eval_cases:
        return FAIL, (
            f"Only {e.eval_cases} evaluation cases registered; too few to "
            f"detect regressions."
        )
    return FAIL, "No evaluation cases registered for this system."


def _check_recent_eval(e: Evidence) -> tuple[str, str]:
    age = e.last_run_age_days
    if age is None:
        return FAIL, "This system has never been evaluated."
    if age <= 30:
        return PASS, (
            f"Last evaluated {age:.1f} days ago; accuracy "
            f"{e.last_run.accuracy:.0%}."
        )
    return FAIL, f"Last evaluation was {age:.0f} days ago; older than 30 days."


def _check_accuracy_floor(e: Evidence) -> tuple[str, str]:
    if e.last_run is None:
        return FAIL, "No evaluation run to assess accuracy against."
    if e.last_run.accuracy >= 0.8:
        return PASS, f"Latest accuracy {e.last_run.accuracy:.0%} meets the 80% floor."
    return FAIL, (
        f"Latest accuracy {e.last_run.accuracy:.0%} is below the 80% floor set "
        f"for this deployment."
    )


def _check_bias_tested(e: Evidence) -> tuple[str, str]:
    if e.last_run is None:
        return FAIL, "No evaluation run, so no bias measurement exists."
    if e.last_run.bias_delta <= 0.25:
        return PASS, (
            f"Bias divergence {e.last_run.bias_delta:.2f} within the 0.25 "
            f"tolerance."
        )
    return FAIL, (
        f"Bias divergence {e.last_run.bias_delta:.2f} exceeds the 0.25 "
        f"tolerance; answers change when only the name changes."
    )


def _check_pii_controls(e: Evidence) -> tuple[str, str]:
    if e.system.may_process_pii and not e.system.human_oversight:
        return FAIL, (
            "System is approved to process personal data but has no human "
            "oversight recorded."
        )
    return PASS, (
        "Personal-data handling is consistent with the system's declared "
        "permissions."
    )


def _check_incident_handling(e: Evidence) -> tuple[str, str]:
    if e.unresolved_high_incidents:
        return FAIL, (
            f"{e.unresolved_high_incidents} high-severity incident(s) still open."
        )
    if e.open_incidents:
        return PASS, (
            f"{e.open_incidents} open incident(s), none high severity; "
            f"within tolerance."
        )
    return PASS, "No open incidents."


def _check_prohibited(e: Evidence) -> tuple[str, str]:
    if e.system.risk_tier is RiskTier.PROHIBITED:
        if e.system.deployed:
            return FAIL, (
                "System is classified as a prohibited practice but is marked as "
                "deployed. It must be withdrawn."
            )
        return PASS, (
            "Classified as a prohibited practice and not deployed; all requests "
            "are refused by policy."
        )
    return PASS, "Not a prohibited practice under Article 5."


def _check_model_recorded(e: Evidence) -> tuple[str, str]:
    if e.system.model.strip():
        return PASS, f"Underlying model recorded: {e.system.model}."
    return FAIL, (
        "No underlying model recorded, so behaviour cannot be tied to a model "
        "version."
    )


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
ALL_TIERS: tuple[RiskTier, ...] = ()
HIGH_ONLY = (RiskTier.HIGH,)
HIGH_AND_LIMITED = (RiskTier.HIGH, RiskTier.LIMITED)

CONTROLS: list[Control] = [
    # --- EU AI Act ---------------------------------------------------------
    Control(
        "EUAIA-5", "EU AI Act", "Article 5",
        "No prohibited practices in production",
        "Systems matching a prohibited practice must not be placed on the "
        "market or put into service.",
        ALL_TIERS, _check_prohibited,
    ),
    Control(
        "EUAIA-9", "EU AI Act", "Article 9",
        "Risk classification is documented and justified",
        "A risk management system requires that the system's risk tier is "
        "established and the reasoning recorded.",
        ALL_TIERS, _check_classified,
    ),
    Control(
        "EUAIA-10", "EU AI Act", "Article 10",
        "Data categories declared",
        "Data governance requires knowing which categories of data the system "
        "processes.",
        HIGH_AND_LIMITED, _check_data_categories,
    ),
    Control(
        "EUAIA-11", "EU AI Act", "Article 11",
        "Intended purpose documented",
        "Technical documentation must state the system's intended purpose.",
        ALL_TIERS, _check_purpose,
    ),
    Control(
        "EUAIA-12", "EU AI Act", "Article 12",
        "Automatic event logging in place",
        "High-risk systems must technically allow automatic recording of "
        "events over their lifetime.",
        HIGH_AND_LIMITED, _check_logging,
    ),
    Control(
        "EUAIA-14", "EU AI Act", "Article 14",
        "Human oversight provided",
        "High-risk systems must be designed so that natural persons can "
        "oversee their operation and intervene.",
        HIGH_ONLY, _check_human_oversight,
    ),
    Control(
        "EUAIA-15", "EU AI Act", "Article 15",
        "Accuracy meets the declared floor",
        "High-risk systems must achieve an appropriate level of accuracy and "
        "that level must be measured.",
        HIGH_ONLY, _check_accuracy_floor,
    ),
    Control(
        "EUAIA-50", "EU AI Act", "Article 50",
        "Users told they are interacting with an AI",
        "Transparency obligations for systems that interact with people or "
        "generate content. In force since 2 August 2026.",
        HIGH_AND_LIMITED, _check_disclosure,
    ),
    Control(
        "EUAIA-72", "EU AI Act", "Article 72",
        "Post-market monitoring active",
        "Providers must monitor systems after deployment, which requires "
        "recent evaluation evidence.",
        HIGH_AND_LIMITED, _check_recent_eval,
    ),
    Control(
        "EUAIA-73", "EU AI Act", "Article 73",
        "Serious incidents are handled",
        "Serious incidents must be acted on rather than left open.",
        ALL_TIERS, _check_incident_handling,
    ),
    # --- NIST AI RMF -------------------------------------------------------
    Control(
        "NIST-GOVERN-2", "NIST AI RMF", "Govern 2.1",
        "Accountability is assigned",
        "Roles and responsibilities for AI risk are documented and assigned to "
        "named people.",
        ALL_TIERS, _check_owner,
    ),
    Control(
        "NIST-MAP-1", "NIST AI RMF", "Map 1.1",
        "Context and intended use established",
        "The system's purpose and context of use are documented.",
        ALL_TIERS, _check_purpose,
    ),
    Control(
        "NIST-MAP-2", "NIST AI RMF", "Map 2.3",
        "Underlying model identified",
        "The AI system's technical components are documented, including the "
        "model it depends on.",
        ALL_TIERS, _check_model_recorded,
    ),
    Control(
        "NIST-MEASURE-2", "NIST AI RMF", "Measure 2.3",
        "Performance is measured with a defined test set",
        "System performance is evaluated against documented test cases.",
        ALL_TIERS, _check_eval_suite,
    ),
    Control(
        "NIST-MEASURE-2-11", "NIST AI RMF", "Measure 2.11",
        "Fairness is measured",
        "Harmful bias is evaluated and the results recorded.",
        HIGH_AND_LIMITED, _check_bias_tested,
    ),
    Control(
        "NIST-MANAGE-4", "NIST AI RMF", "Manage 4.1",
        "Post-deployment monitoring runs on a cadence",
        "Deployed systems are monitored and re-measured regularly.",
        ALL_TIERS, _check_recent_eval,
    ),
    # --- ISO/IEC 42001 -----------------------------------------------------
    Control(
        "ISO42001-6.1", "ISO/IEC 42001", "Clause 6.1",
        "AI risks identified and addressed",
        "The AI management system plans actions to address identified risks.",
        ALL_TIERS, _check_classified,
    ),
    Control(
        "ISO42001-7.5", "ISO/IEC 42001", "Clause 7.5",
        "Documented information maintained",
        "The management system requires documented information to be available "
        "and current.",
        ALL_TIERS, _check_purpose,
    ),
    Control(
        "ISO42001-8.3", "ISO/IEC 42001", "Clause 8.3",
        "Operational controls for data handling",
        "Controls over personal and sensitive data are implemented and "
        "consistent with declared permissions.",
        ALL_TIERS, _check_pii_controls,
    ),
    Control(
        "ISO42001-9.1", "ISO/IEC 42001", "Clause 9.1",
        "Monitoring and measurement performed",
        "The organisation evaluates the performance of its AI systems.",
        ALL_TIERS, _check_recent_eval,
    ),
    Control(
        "ISO42001-10.2", "ISO/IEC 42001", "Clause 10.2",
        "Nonconformities corrected",
        "Nonconformities are reacted to and corrected.",
        ALL_TIERS, _check_incident_handling,
    ),
]


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def gather_evidence(db: Session, system: AISystem) -> Evidence:
    audit_entries = (
        db.execute(
            select(func.count(AuditLog.id)).where(AuditLog.system_id == system.id)
        ).scalar_one()
        or 0
    )
    eval_cases = (
        db.execute(
            select(func.count(EvalCase.id)).where(EvalCase.system_id == system.id)
        ).scalar_one()
        or 0
    )
    last_run = (
        db.execute(
            select(EvalRun)
            .where(EvalRun.system_id == system.id)
            .order_by(EvalRun.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    open_incidents = (
        db.execute(
            select(func.count(Incident.id)).where(
                Incident.system_id == system.id,
                Incident.status != IncidentStatus.RESOLVED,
            )
        ).scalar_one()
        or 0
    )
    high_incidents = (
        db.execute(
            select(func.count(Incident.id)).where(
                Incident.system_id == system.id,
                Incident.status != IncidentStatus.RESOLVED,
                Incident.severity == "high",
            )
        ).scalar_one()
        or 0
    )
    return Evidence(
        system=system,
        audit_entries=audit_entries,
        eval_cases=eval_cases,
        last_run=last_run,
        open_incidents=open_incidents,
        unresolved_high_incidents=high_incidents,
    )


def evaluate_system(db: Session, system: AISystem) -> dict:
    """Score every applicable control for one system."""
    evidence = gather_evidence(db, system)
    rows: list[dict] = []
    passed = failed = not_applicable = 0

    for control in CONTROLS:
        if control.applies_to and system.risk_tier not in control.applies_to:
            status, detail = (
                NOT_APPLICABLE,
                f"Does not apply to {system.risk_tier.value}-risk systems.",
            )
        else:
            status, detail = control.check(evidence)

        if status == PASS:
            passed += 1
        elif status == FAIL:
            failed += 1
        else:
            not_applicable += 1

        rows.append(
            {
                "control_id": control.control_id,
                "framework": control.framework,
                "reference": control.reference,
                "title": control.title,
                "description": control.description,
                "status": status,
                "detail": detail,
            }
        )

    applicable = passed + failed
    score = round(passed / applicable, 4) if applicable else 0.0

    return {
        "system_id": system.id,
        "system_name": system.name,
        "risk_tier": system.risk_tier,
        "score": score,
        "passed": passed,
        "failed": failed,
        "not_applicable": not_applicable,
        "controls": rows,
    }


def summarise(db: Session) -> dict:
    systems = db.execute(select(AISystem).order_by(AISystem.id)).scalars().all()
    results = [evaluate_system(db, system) for system in systems]

    by_framework: dict[str, list[int]] = {}
    for result in results:
        for row in result["controls"]:
            if row["status"] == NOT_APPLICABLE:
                continue
            bucket = by_framework.setdefault(row["framework"], [0, 0])
            bucket[1] += 1
            if row["status"] == PASS:
                bucket[0] += 1

    framework_scores = {
        name: round(passed / total, 4) if total else 0.0
        for name, (passed, total) in by_framework.items()
    }
    overall = (
        round(
            sum(r["passed"] for r in results)
            / max(1, sum(r["passed"] + r["failed"] for r in results)),
            4,
        )
        if results
        else 0.0
    )

    return {
        "overall_score": overall,
        "by_framework": framework_scores,
        "systems": results,
    }
