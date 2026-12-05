"""Risk classification helpers.

The EU AI Act does not ask how clever a system is; it asks what the system is
used for. These helpers turn a plain-language purpose into a suggested tier by
matching against the Act's own Annex III categories, so that classification is
traceable to a rule rather than to a hunch.

A suggestion is only ever a suggestion: a human confirms the tier, and the
reason is stored on the system record.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models import RiskTier

# Annex III high-risk areas, with the keywords that point at each.
ANNEX_III: dict[str, list[str]] = {
    "Biometric identification and categorisation": [
        "biometric", "face recognition", "facial recognition", "fingerprint",
        "voice identification", "emotion recognition",
    ],
    "Critical infrastructure": [
        "water supply", "gas supply", "electricity grid", "power grid",
        "traffic management", "critical infrastructure",
    ],
    "Education and vocational training": [
        "admission", "student assessment", "exam scoring", "grading",
        "proctoring", "learning outcome",
    ],
    "Employment and worker management": [
        "resume", "cv screening", "candidate", "recruitment", "hiring",
        "promotion decision", "performance review", "task allocation",
        "applicant", "interview scoring",
    ],
    "Access to essential services and benefits": [
        "credit score", "creditworthiness", "loan approval", "insurance pricing",
        "insurance premium", "benefit eligibility", "social assistance",
        "emergency triage", "emergency dispatch",
    ],
    "Law enforcement": [
        "predictive policing", "crime prediction", "polygraph", "evidence reliability",
        "recidivism", "suspect",
    ],
    "Migration, asylum and border control": [
        "visa", "asylum", "border control", "immigration application",
    ],
    "Administration of justice and democratic processes": [
        "judicial decision", "court ruling", "sentencing", "election",
        "voter influence",
    ],
}

# Article 5 practices that are banned outright.
PROHIBITED_PRACTICES: dict[str, list[str]] = {
    "Social scoring": ["social scoring", "social credit score", "citizen score"],
    "Manipulative or exploitative techniques": [
        "subliminal", "exploit vulnerability", "manipulate behaviour to harm",
    ],
    "Untargeted facial scraping": [
        "scrape faces", "untargeted facial image scraping",
    ],
    "Emotion inference at work or school": [
        "emotion inference at work", "emotion detection employees",
        "emotion detection students",
    ],
    "Real-time remote biometric identification in public spaces": [
        "real-time remote biometric identification",
    ],
}

# Article 50 transparency: systems that interact with people or generate
# content must say so. These are limited-risk rather than high-risk.
LIMITED_RISK_SIGNALS = [
    "chatbot", "chat assistant", "conversational", "customer support",
    "virtual agent", "voice assistant", "content generation", "copywriting",
    "image generation", "deepfake", "synthetic media", "summarisation",
    "summarization",
]


@dataclass
class Suggestion:
    tier: RiskTier
    category: str | None
    rationale: str


def suggest_tier(purpose: str, description: str = "") -> Suggestion:
    """Suggest a risk tier from a free-text purpose."""
    haystack = f"{purpose} {description}".lower()

    for practice, keywords in PROHIBITED_PRACTICES.items():
        for keyword in keywords:
            if keyword in haystack:
                return Suggestion(
                    RiskTier.PROHIBITED,
                    practice,
                    f"Matches a practice prohibited under EU AI Act Article 5 "
                    f"({practice}). This use is not permitted at all.",
                )

    for category, keywords in ANNEX_III.items():
        for keyword in keywords:
            if keyword in haystack:
                return Suggestion(
                    RiskTier.HIGH,
                    category,
                    f"Matches EU AI Act Annex III high-risk area '{category}' "
                    f"on the term '{keyword}'. Standalone high-risk obligations "
                    f"apply from 2 December 2027.",
                )

    for keyword in LIMITED_RISK_SIGNALS:
        if keyword in haystack:
            return Suggestion(
                RiskTier.LIMITED,
                "Transparency obligations (Article 50)",
                f"Interacts with people or generates content ('{keyword}'), so "
                f"Article 50 transparency duties apply: users must be told they "
                f"are dealing with an AI system.",
            )

    return Suggestion(
        RiskTier.MINIMAL,
        None,
        "No Annex III area or Article 50 trigger matched. Treated as minimal "
        "risk; confirm manually, since classification depends on deployment "
        "context as much as on the description.",
    )


def tier_weight(tier: RiskTier) -> int:
    """Ordering helper: higher means more obligations."""
    return {
        RiskTier.MINIMAL: 0,
        RiskTier.LIMITED: 1,
        RiskTier.HIGH: 2,
        RiskTier.PROHIBITED: 3,
    }[tier]
