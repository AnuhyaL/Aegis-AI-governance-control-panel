"""Personal-data detection and redaction.

Two detectors, in order of preference:

1. Microsoft Presidio, if it is installed. It adds named-entity recognition,
   so it catches person names, locations and organisations that no regular
   expression can find reliably.
2. A built-in regular-expression detector, always available. It covers the
   structured identifiers that matter most (email, phone, card, national ID,
   IP address, IBAN) plus a conservative name heuristic.

The fallback means the project runs on a clean machine with no model
downloads, which matters for anyone cloning the repo. The trade-off is
recall on unstructured identifiers, and that trade-off is stated here rather
than hidden: see `DETECTOR_NOTE`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

DETECTOR_NOTE = (
    "Regex detection catches structured identifiers reliably but misses "
    "free-form names and addresses. Install presidio-analyzer for NER-backed "
    "detection before relying on this in production."
)

# Luhn-checkable card numbers, 13-19 digits with optional separators.
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")

_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        0.95,
    ),
    (
        "PHONE",
        re.compile(
            r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(\d{2,4}\)[ .-]?)?"
            r"\d{3}[ .-]?\d{3,4}(?:[ .-]?\d{2,4})?(?!\d)"
        ),
        0.6,
    ),
    (
        "US_SSN",
        re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"),
        0.9,
    ),
    (
        "IN_AADHAAR",
        re.compile(r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b"),
        0.6,
    ),
    (
        "IN_PAN",
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
        0.8,
    ),
    (
        "IP_ADDRESS",
        re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
            r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"
        ),
        0.7,
    ),
    (
        "IBAN",
        re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
        0.8,
    ),
    (
        "PASSPORT",
        re.compile(r"\b[A-Z]{1,2}\d{6,9}\b"),
        0.45,
    ),
]

# Names following an explicit cue. Deliberately narrow: a broad name regex
# produces more false positives than it is worth.
_NAME_CUE_RE = re.compile(
    r"\b(?:name is|named|from|for|customer|client|patient|applicant|mr\.?|mrs\.?|ms\.?|dr\.?)"
    r"\s+((?:[A-Z][a-z]{1,20})(?:\s+[A-Z][a-z]{1,20}){0,2})\b"
)

_NAME_STOPWORDS = {
    "The", "This", "That", "There", "These", "Those", "Our", "Your", "Their",
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December", "Monday", "Tuesday",
    "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "India", "America",
}


@dataclass
class PIIFinding:
    kind: str
    start: int
    end: int
    confidence: float
    detector: str

    def as_dict(self) -> dict:
        return asdict(self)


def _luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for index, char in enumerate(digits):
        digit = int(char)
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _overlaps(a: PIIFinding, b: PIIFinding) -> bool:
    return a.start < b.end and b.start < a.end


def _dedupe(findings: list[PIIFinding]) -> list[PIIFinding]:
    """Keep the highest-confidence finding for each overlapping span."""
    ordered = sorted(findings, key=lambda f: (-f.confidence, f.start))
    kept: list[PIIFinding] = []
    for finding in ordered:
        if not any(_overlaps(finding, existing) for existing in kept):
            kept.append(finding)
    return sorted(kept, key=lambda f: f.start)


class RegexDetector:
    """Always-available detector based on regular expressions."""

    name = "regex"

    def detect(self, text: str) -> list[PIIFinding]:
        findings: list[PIIFinding] = []

        for kind, pattern, confidence in _PATTERNS:
            for match in pattern.finditer(text):
                findings.append(
                    PIIFinding(kind, match.start(), match.end(), confidence, self.name)
                )

        # Card numbers get a checksum test, which lifts confidence a long way.
        for match in _CARD_RE.finditer(text):
            digits = re.sub(r"\D", "", match.group())
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                findings.append(
                    PIIFinding(
                        "CREDIT_CARD", match.start(), match.end(), 0.95, self.name
                    )
                )

        for match in _NAME_CUE_RE.finditer(text):
            candidate = match.group(1)
            if candidate.split()[0] in _NAME_STOPWORDS:
                continue
            findings.append(
                PIIFinding(
                    "PERSON",
                    match.start(1),
                    match.end(1),
                    0.55,
                    self.name,
                )
            )

        return _dedupe(findings)


class PresidioDetector:
    """Named-entity detector, used when presidio-analyzer is installed."""

    name = "presidio"
    entities = [
        "PERSON",
        "EMAIL_ADDRESS",
        "PHONE_NUMBER",
        "CREDIT_CARD",
        "US_SSN",
        "IBAN_CODE",
        "IP_ADDRESS",
        "LOCATION",
        "DATE_TIME",
        "MEDICAL_LICENSE",
        "IN_AADHAAR",
        "IN_PAN",
    ]

    def __init__(self) -> None:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        self._engine = AnalyzerEngine()

    def detect(self, text: str) -> list[PIIFinding]:
        results = self._engine.analyze(text=text, language="en")
        findings = [
            PIIFinding(r.entity_type, r.start, r.end, float(r.score), self.name)
            for r in results
            # DATE_TIME alone is rarely identifying and creates a lot of noise.
            if r.entity_type != "DATE_TIME"
        ]
        return _dedupe(findings)


def _build_detector():
    try:
        detector = PresidioDetector()
    except Exception:  # pragma: no cover - depends on optional install
        return RegexDetector()
    return detector


_detector = None


def get_detector():
    """Lazily build the detector so import stays cheap."""
    global _detector
    if _detector is None:
        _detector = _build_detector()
    return _detector


def detect(text: str, min_confidence: float = 0.0) -> list[PIIFinding]:
    findings = get_detector().detect(text or "")
    return [f for f in findings if f.confidence >= min_confidence]


def redact(text: str, findings: list[PIIFinding]) -> str:
    """Replace each finding with a type placeholder, right to left."""
    if not findings:
        return text
    result = text
    for finding in sorted(findings, key=lambda f: f.start, reverse=True):
        result = f"{result[: finding.start]}[{finding.kind}]{result[finding.end :]}"
    return result


def active_detector_name() -> str:
    return get_detector().name
