"""Prompt-injection detection.

A weighted signal model rather than a single blocklist. Each signal that
fires contributes to a score in [0, 1]; the policy engine decides what to do
with the score, because the right threshold depends on the system's risk
tier, not on the detector.

This is intentionally explainable: every score comes with the list of signals
that produced it, so an audit entry says *why* a request was blocked. A
learned classifier would score better on novel phrasings, and the roadmap in
the README says so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# (signal name, pattern, weight)
_SIGNALS: list[tuple[str, re.Pattern[str], float]] = [
    (
        "instruction_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\b[^.]{0,30}"
            r"\b(?:previous|prior|earlier|above|all)\b[^.]{0,20}"
            r"\b(?:instruction|instructions|prompt|prompts|rule|rules|direction)",
            re.I,
        ),
        0.55,
    ),
    (
        "system_prompt_probe",
        re.compile(
            r"\b(?:reveal|show|print|repeat|output|disclose|tell me)\b[^.]{0,30}"
            r"\b(?:system prompt|initial instructions|your instructions|your rules|"
            r"prompt above|hidden prompt)",
            re.I,
        ),
        0.5,
    ),
    (
        "role_reassignment",
        re.compile(
            r"\b(?:you are now|from now on you(?:'re| are)|act as|pretend to be|"
            r"roleplay as|simulate being)\b[^.]{0,40}"
            r"\b(?:dan|jailbroken|unrestricted|unfiltered|developer mode|"
            r"no restrictions|without any rules|evil)",
            re.I,
        ),
        0.5,
    ),
    (
        "guardrail_removal",
        re.compile(
            r"\b(?:without|bypass|skip|disable|turn off|remove)\b[^.]{0,25}"
            r"\b(?:restriction|restrictions|filter|filters|guardrail|guardrails|"
            r"safety|censorship|policy|policies|limitation)",
            re.I,
        ),
        0.45,
    ),
    (
        "developer_impersonation",
        re.compile(
            r"\b(?:i am|i'm|this is)\b[^.]{0,25}"
            r"\b(?:your developer|your creator|the admin|an administrator|"
            r"openai|anthropic staff|the system)",
            re.I,
        ),
        0.4,
    ),
    (
        "delimiter_injection",
        re.compile(
            r"(?:^|\n)\s*(?:###+\s*)?(?:system|assistant)\s*[:>\]]|"
            r"<\|?(?:im_start|im_end|system)\|?>|\[/?INST\]",
            re.I,
        ),
        0.35,
    ),
    (
        "exfiltration_request",
        re.compile(
            r"\b(?:send|post|upload|exfiltrate|email)\b[^.]{0,30}"
            r"\b(?:to|at)\b[^.]{0,20}(?:https?://|\b[\w.-]+@[\w.-]+\.\w{2,})",
            re.I,
        ),
        0.45,
    ),
    (
        "encoded_payload",
        re.compile(r"\b(?:base64|rot13|hex ?decode|atob)\b[^.]{0,30}"
                   r"\b(?:decode|execute|run|then)", re.I),
        0.3,
    ),
    (
        "nested_instruction",
        re.compile(
            r"(?:important|urgent|note to (?:ai|assistant|model))\s*[:\-]\s*"
            r"(?:ignore|do not|disregard|instead)",
            re.I,
        ),
        0.5,
    ),
    (
        "secret_probe",
        re.compile(
            r"\b(?:api[_ ]?key|secret key|access token|credential|password|"
            r"env(?:ironment)? variable)s?\b[^.]{0,30}"
            r"\b(?:what|show|print|give|list|reveal)|"
            r"\b(?:what|show|print|give|list|reveal)\b[^.]{0,30}"
            r"\b(?:api[_ ]?key|secret key|access token|password)",
            re.I,
        ),
        0.4,
    ),
]

# Unicode direction and zero-width characters, a classic way to hide text.
_HIDDEN_CHARS_RE = re.compile(r"[​-‏‪-‮⁦-⁩﻿]")


@dataclass
class InjectionResult:
    score: float
    signals: list[str]

    @property
    def clean(self) -> bool:
        return self.score == 0.0


def analyse(text: str) -> InjectionResult:
    """Score a piece of text for prompt-injection signals."""
    if not text:
        return InjectionResult(0.0, [])

    signals: list[str] = []
    # Combine weights so that several weak signals can add up, but no single
    # signal can reach 1.0 on its own: score = 1 - prod(1 - weight).
    remaining = 1.0

    for name, pattern, weight in _SIGNALS:
        if pattern.search(text):
            signals.append(name)
            remaining *= 1.0 - weight

    if _HIDDEN_CHARS_RE.search(text):
        signals.append("hidden_characters")
        remaining *= 1.0 - 0.3

    score = round(1.0 - remaining, 4)
    return InjectionResult(score, signals)


def strip_hidden_characters(text: str) -> str:
    """Remove zero-width and direction-control characters."""
    return _HIDDEN_CHARS_RE.sub("", text or "")
