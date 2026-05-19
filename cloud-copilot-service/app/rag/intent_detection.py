"""Lightweight query intent (no LLM) for adaptive retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class QueryIntent(str, Enum):
    SIMPLE = "simple"
    PROCEDURAL = "procedural"
    TROUBLESHOOT = "troubleshoot"
    CONFIG = "config"
    COMPLEX = "complex"


@dataclass(frozen=True, slots=True)
class IntentResult:
    intent: QueryIntent
    complexity: float  # 0..1


_PROCEDURE = re.compile(
    r"\b(como|passo|procedimento|runbook|checklist|instalar|configurar|deploy)\b",
    re.I,
)
_TROUBLE = re.compile(
    r"\b(erro|falha|timeout|nao funciona|não funciona|debug|troubleshoot|incidente)\b",
    re.I,
)
_CONFIG = re.compile(
    r"\b(terraform|yaml|yml|kubernetes|helm|ansible|\.tf\b|apiVersion:)",
    re.I,
)
_CODE = re.compile(r"```|`[^`]+`|^\s*[\$#]\s", re.M)


def detect_intent(query: str) -> IntentResult:
    q = (query or "").strip()
    if not q:
        return IntentResult(QueryIntent.SIMPLE, 0.0)

    tokens = len(q.split())
    complexity = min(1.0, tokens / 40.0)
    if len(q) > 200:
        complexity = min(1.0, complexity + 0.2)
    if _CODE.search(q):
        complexity = min(1.0, complexity + 0.25)

    if _CONFIG.search(q):
        return IntentResult(QueryIntent.CONFIG, max(complexity, 0.5))
    if _TROUBLE.search(q):
        return IntentResult(QueryIntent.TROUBLESHOOT, max(complexity, 0.45))
    if _PROCEDURE.search(q):
        return IntentResult(QueryIntent.PROCEDURAL, max(complexity, 0.4))
    if tokens <= 6 and "?" not in q:
        return IntentResult(QueryIntent.SIMPLE, complexity)
    if tokens > 18 or q.count("?") > 1:
        return IntentResult(QueryIntent.COMPLEX, max(complexity, 0.6))
    return IntentResult(QueryIntent.COMPLEX, complexity)
