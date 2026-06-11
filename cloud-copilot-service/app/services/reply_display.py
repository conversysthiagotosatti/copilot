"""Formatação da resposta exibida ao utilizador (sem metadados de governança)."""

from __future__ import annotations

import re

_GOVERNANCE_FOOTER_RE = re.compile(
    r"\n---\s*\n\*\*Governança de resposta \(Controlled Enterprise Reasoning\)\*\*[\s\S]*$",
    re.IGNORECASE,
)
_GOVERNANCE_INLINE_RE = re.compile(
    r"\n\*\*Governança de resposta \(Controlled Enterprise Reasoning\)\*\*[\s\S]*$",
    re.IGNORECASE,
)


def strip_governance_from_reply(text: str) -> str:
    """Remove rodapé Controlled Enterprise Reasoning da resposta ao utilizador."""
    if not (text or "").strip():
        return text or ""
    out = text.strip()
    out = _GOVERNANCE_FOOTER_RE.sub("", out)
    out = _GOVERNANCE_INLINE_RE.sub("", out)
    return out.strip()
