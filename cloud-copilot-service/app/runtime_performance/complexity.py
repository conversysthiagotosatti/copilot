"""Query complexity classifier — fast vs deep pipeline routing."""

from __future__ import annotations

import re

from app.runtime_performance.types import PipelineMode

_COMPLEX = re.compile(
    r"\b("
    r"arquitetura\s+completa|design\s+detalhado|troubleshoot\s+complexo|"
    r"root\s+cause|migra[cç][aã]o\s+multi|compliance|governan[cç]a\s+avan[cç]ada|"
    r"workflow\s+ia|multi[- ]?tenant\s+isolamento|threat\s+model"
    r")\b",
    re.I,
)

_REASONING_HEAVY = re.compile(
    r"\b(por\s+que|compare|trade[- ]?off|pr[oó]s\s+e\s+contras|"
    r"decis[aã]o\s+arquitetural|estrat[eé]gia)\b",
    re.I,
)


def classify_complexity(
    query: str,
    *,
    metadata: dict | None = None,
    max_fast_chars: int = 280,
) -> PipelineMode:
    """Route to fast pipeline unless query clearly needs deep reasoning."""
    meta = dict(metadata or {})
    hinted = str(meta.get("pipeline_mode") or meta.get("complexity") or "").lower()
    if hinted in ("fast", "deep"):
        return hinted  # type: ignore[return-value]

    q = (query or "").strip()
    if not q:
        return "fast"

    if meta.get("force_deep_pipeline") or meta.get("rag_regeneration_boost"):
        return "deep"

    if _COMPLEX.search(q) or (_REASONING_HEAVY.search(q) and len(q) > 120):
        return "deep"

    response_type = str(meta.get("response_type") or "").lower()
    if response_type in ("architecture", "sizing", "recommendation") and len(q) > 400:
        return "deep"

    if len(q) <= max_fast_chars and not _REASONING_HEAVY.search(q):
        return "fast"

    if len(q) > 600:
        return "deep"

    return "fast"
