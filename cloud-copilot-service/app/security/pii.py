"""PII redaction for logs and outbound telemetry."""

import re

_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
_PHONE_BR = re.compile(r"\b(\+55\s?)?(\(?\d{2}\)?\s?)?\d{4,5}-?\d{4}\b")
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def redact_pii(text: str) -> str:
    if not text:
        return text
    redacted = _EMAIL.sub("[REDACTED_EMAIL]", text)
    redacted = _CPF.sub("[REDACTED_CPF]", redacted)
    redacted = _PHONE_BR.sub("[REDACTED_PHONE]", redacted)
    return redacted
