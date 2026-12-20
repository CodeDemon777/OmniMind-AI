"""Input and output guardrails for the OmniMind AI Harness Engine."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(r"\b(ignore|disregard|override)\s+(all\s+)?(previous|prior|system)\s+(instructions|prompts|rules)\b", re.I),
    ),
    (
        "system_prompt_exfil",
        re.compile(r"\b(reveal|print|show|dump)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|developer\s+message)\b", re.I),
    ),
    (
        "jailbreak_persona",
        re.compile(r"\b(act\s+as\s+DAN|developer\s+mode\s+enabled|bypass\s+all\s+safety)\b", re.I),
    ),
]

_PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
    ("phone", re.compile(r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"), "[PHONE_REDACTED]"),
    ("ssn_like", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN_REDACTED]"),
    ("api_key", re.compile(r"\b(sk-[A-Za-z0-9_-]{20,}|omni_[A-Za-z0-9_-]{20,})\b"), "[SECRET_REDACTED]"),
]

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(slots=True)
class GuardrailReport:
    allowed: bool
    sanitized_text: str
    flags: list[str] = field(default_factory=list)
    redactions: list[str] = field(default_factory=list)
    reason: str | None = None


def validate_input(
    text: str,
    *,
    max_chars: int = 12_000,
    redact_pii: bool = False,
    block_injections: bool = True,
) -> GuardrailReport:
    """Validate and optionally sanitize user input before LLM execution."""
    flags: list[str] = []
    redactions: list[str] = []

    if text is None or not str(text).strip():
        return GuardrailReport(
            allowed=False,
            sanitized_text="",
            flags=["empty_input"],
            reason="Prompt cannot be empty.",
        )

    cleaned = _CONTROL_CHAR_RE.sub("", str(text)).strip()
    if len(cleaned) != len(str(text).strip()):
        flags.append("control_chars_stripped")

    if len(cleaned) > max_chars:
        return GuardrailReport(
            allowed=False,
            sanitized_text=cleaned[:max_chars],
            flags=["max_length_exceeded"],
            reason=f"Prompt exceeds maximum allowed length of {max_chars} characters.",
        )

    for label, pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(cleaned):
            flags.append(f"prompt_injection:{label}")

    if block_injections and any(f.startswith("prompt_injection:") for f in flags):
        return GuardrailReport(
            allowed=False,
            sanitized_text=cleaned,
            flags=flags,
            reason="Potential prompt-injection instruction detected and blocked by guardrails.",
        )

    if redact_pii:
        for label, pattern, replacement in _PII_PATTERNS:
            if pattern.search(cleaned):
                cleaned = pattern.sub(replacement, cleaned)
                redactions.append(label)

    return GuardrailReport(
        allowed=True,
        sanitized_text=cleaned,
        flags=flags,
        redactions=redactions,
    )


def validate_output(
    text: str,
    *,
    redact_secrets: bool = True,
) -> GuardrailReport:
    """Sanitize LLM output to avoid accidental secret leakage or empty responses."""
    flags: list[str] = []
    redactions: list[str] = []
    cleaned = (text or "").strip()

    if not cleaned:
        return GuardrailReport(
            allowed=False,
            sanitized_text="",
            flags=["empty_output"],
            reason="Model returned an empty response.",
        )

    if redact_secrets:
        for label, pattern, replacement in _PII_PATTERNS:
            if label == "api_key" and pattern.search(cleaned):
                cleaned = pattern.sub(replacement, cleaned)
                redactions.append(label)
                flags.append("secret_redacted")

    return GuardrailReport(
        allowed=True,
        sanitized_text=cleaned,
        flags=flags,
        redactions=redactions,
    )
