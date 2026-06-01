"""Response type classifier — architecture vs factual vs sizing."""

from __future__ import annotations

import re

from app.controlled_reasoning.types import ResponseType

_ARCH_PATTERNS = re.compile(
    r"\b("
    r"arquitetura|architecture|cluster|kubernetes|k8s|alta\s+disponibilidade|\bha\b|"
    r"escal[aá]vel|sizing|dimensionamento|infraestrutura|produ[cç][aã]o|"
    r"\bcloud\b|\bgpu\b|multi[- ]?tenant|microsservi[cç]o|microservice|"
    r"observabilidade|prometheus|grafana|postgresql|postgres|redis|"
    r"failover|replication|helm|ingress|terraform|vmware|"
    r"saas|paas|iaas|llm|rag\b|copilot"
    r")\b",
    re.I,
)

_SIZING_PATTERNS = re.compile(
    r"\b(capacidade|capacity|nodes?|vcpu|ram|throughput|qps|rps|"
    r"dimensionar|sizing|workload|recursos|recurso)\b",
    re.I,
)

_FACTUAL_PATTERNS = re.compile(
    r"\b(o\s+que\s+[eé]|qual\s+(?:a\s+)?(porta|comando|vers[aã]o)|\brfc\b|"
    r"como\s+instalar|passo\s+a\s+passo|defini[cç][aã]o\s+de)\b",
    re.I,
)

_TROUBLESHOOT_PATTERNS = re.compile(
    r"\b(erro|error|falha|debug|troubleshoot|diagn[oó]stico|"
    r"n[aã]o\s+funciona|timeout|crash|log)\b",
    re.I,
)

_RECOMMEND_PATTERNS = re.compile(
    r"\b(recomend|sugest|melhor\s+pr[aá]tica|best\s+practice|"
    r"deveria|ideal|optimal|trade[- ]?off)\b",
    re.I,
)


def classify_response_type(
    query: str,
    *,
    metadata: dict | None = None,
) -> ResponseType:
    q = (query or "").strip()
    meta = metadata or {}
    hinted = str(meta.get("response_type") or meta.get("governance_intent") or "").lower()
    if hinted in GOVERNANCE_POLICIES_KEYS:
        return hinted  # type: ignore[return-value]

    if _FACTUAL_PATTERNS.search(q):
        if re.search(
            r"\b(qual\s+(?:a\s+)?(porta|comando|vers[aã]o)|o\s+que\s+[eé]|defini[cç][aã]o)\b",
            q,
            re.I,
        ):
            return "factual"
        if not _ARCH_PATTERNS.search(q):
            return "factual"
    if _SIZING_PATTERNS.search(q) and _ARCH_PATTERNS.search(q):
        return "sizing"
    if _SIZING_PATTERNS.search(q):
        return "sizing"
    if _TROUBLESHOOT_PATTERNS.search(q) and not _ARCH_PATTERNS.search(q):
        return "troubleshooting"
    if _RECOMMEND_PATTERNS.search(q):
        return "recommendation"
    if _ARCH_PATTERNS.search(q):
        return "architecture"
    return "factual"


GOVERNANCE_POLICIES_KEYS = frozenset(
    {
        "factual",
        "architecture",
        "sizing",
        "recommendation",
        "troubleshooting",
        "operational",
        "best_practice",
    }
)
