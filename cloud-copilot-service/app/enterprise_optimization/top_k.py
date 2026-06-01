"""Governance-aware dynamic top-k (extends existing resolve_top_k)."""

from __future__ import annotations

from app.config.settings import Settings
from app.rag.dynamic_top_k import resolve_top_k
from app.rag.governance.policies import classify_retrieval_intent
from app.rag.intent_detection import QueryIntent, detect_intent


def resolve_enterprise_top_k(
    *,
    settings: Settings,
    query: str,
    metadata: dict | None = None,
    intent: QueryIntent | None = None,
) -> tuple[int, int, dict]:
    """
    Layer on top of resolve_top_k using governance retrieval intent.
    Returns (retrieve_k, llm_k, stats).
    """
    meta = dict(metadata or {})
    intent_result = intent or detect_intent(query).intent
    retrieve, llm_k = resolve_top_k(
        settings=settings,
        intent=intent_result,
        query=query,
        metadata=meta,
    )

    if not getattr(settings, "runtime_enterprise_optimization_enabled", True):
        return retrieve, llm_k, {"retrieve_k": retrieve, "llm_k": llm_k}

    if not getattr(settings, "runtime_dynamic_top_k_enabled", True):
        return retrieve, llm_k, {"retrieve_k": retrieve, "llm_k": llm_k}

    gov_intent = classify_retrieval_intent(
        query, metadata_intent=str(meta.get("governance_intent") or "")
    )
    overrides = {
        "architecture": (8, 6),
        "general": (5, 4),
        "chat": (4, 3),
    }
    arch_intents = {
        "architecture",
        "sizing",
        "infrastructure",
        "security",
        "postgresql",
        "observability",
        "siem",
        "kubernetes",
        "vmware",
    }
    if gov_intent in arch_intents:
        gov_intent = "architecture"

    if intent_result == QueryIntent.SIMPLE:
        target_r, target_l = 3, 2
    elif gov_intent in overrides:
        target_r, target_l = overrides[gov_intent]
    elif intent_result == QueryIntent.COMPLEX:
        target_r, target_l = 10, 7
    else:
        target_r, target_l = retrieve, llm_k

    retrieve = max(3, min(target_r, settings.rag_retrieve_top_k_max))
    llm_k = max(1, min(target_l, retrieve, settings.rag_llm_top_k_max))
    return retrieve, llm_k, {
        "retrieve_k": retrieve,
        "llm_k": llm_k,
        "governance_intent": gov_intent,
        "query_intent": intent_result.value if hasattr(intent_result, "value") else str(intent_result),
    }
