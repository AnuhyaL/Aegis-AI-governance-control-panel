"""Tests for the personal-data detector."""

from __future__ import annotations

from app.governance import pii


def kinds(text: str) -> set[str]:
    return {f.kind for f in pii.detect(text)}


def test_detects_email():
    assert "EMAIL" in kinds("Please contact john.smith@example.com about this.")


def test_detects_valid_credit_card_via_luhn():
    # 4111 1111 1111 1111 is the standard Visa test number and passes Luhn.
    assert "CREDIT_CARD" in kinds("My card 4111 1111 1111 1111 was charged twice.")


def test_ignores_number_that_fails_luhn():
    found = kinds("Reference number 1234 5678 9012 3456 was quoted.")
    assert "CREDIT_CARD" not in found


def test_detects_ssn():
    assert "US_SSN" in kinds("SSN 123-45-6789 on file.")


def test_detects_name_after_cue():
    assert "PERSON" in kinds("The customer name is Maria Gonzalez and she called.")


def test_does_not_flag_month_as_name():
    assert "PERSON" not in kinds("The invoice is from March and is overdue.")


def test_redaction_replaces_every_finding():
    text = "Email john@example.com or call 415-555-0132."
    findings = pii.detect(text)
    redacted = pii.redact(text, findings)
    assert "john@example.com" not in redacted
    assert "[EMAIL]" in redacted


def test_redaction_preserves_surrounding_text():
    text = "Order 4471 belongs to john@example.com now."
    redacted = pii.redact(text, pii.detect(text))
    assert redacted.startswith("Order 4471 belongs to ")
    assert redacted.endswith(" now.")


def test_clean_text_has_no_findings():
    assert pii.detect("What are your opening hours on public holidays?") == []


def test_overlapping_findings_are_deduplicated():
    text = "Card 4111 1111 1111 1111 charged."
    findings = pii.detect(text)
    spans = [(f.start, f.end) for f in findings]
    # No two findings may overlap after de-duplication.
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            a, b = spans[i], spans[j]
            assert a[1] <= b[0] or b[1] <= a[0]
