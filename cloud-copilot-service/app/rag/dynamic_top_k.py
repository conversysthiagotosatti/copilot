"""Adaptive retrieve_k / llm_k based on intent, scores, and tenant config."""

from __future__ import annotations

from app.config.settings import Settings
from app.rag.intent_detection import QueryIntent


def resolve_top_k(
    *,
    settings: Settings,
    intent: QueryIntent,
    query: str,
    metadata: dict | None = None,
) -> tuple[int, int]:
    """
    Strategy: retrieve top N → rerank/merge → send top M to LLM.
    Defaults tuned for sub-second retrieval (N=10, M=4).
    """
    meta = metadata or {}
    retrieve = int(meta.get("rag_retrieve_top_k") or settings.rag_retrieve_top_k)
    llm_k = int(meta.get("rag_llm_top_k") or settings.rag_llm_top_k)

    if intent == QueryIntent.SIMPLE:
        retrieve = min(retrieve, 8)
        llm_k = min(llm_k, 3)
    elif intent in (QueryIntent.PROCEDURAL, QueryIntent.TROUBLESHOOT):
        retrieve = min(max(retrieve, 10), settings.rag_retrieve_top_k_max)
        llm_k = min(max(llm_k, 4), settings.rag_llm_top_k_max)
    elif intent == QueryIntent.CONFIG:
        retrieve = min(max(retrieve, 10), settings.rag_retrieve_top_k_max)
        llm_k = min(max(llm_k, 5), settings.rag_llm_top_k_max)
    elif intent == QueryIntent.COMPLEX:
        retrieve = min(settings.rag_retrieve_top_k_max, retrieve + 2)
        llm_k = min(settings.rag_llm_top_k_max, llm_k + 1)

    q_len = len((query or "").strip())
    if q_len < 40:
        retrieve = min(retrieve, 8)
    elif q_len > 300:
        retrieve = min(settings.rag_retrieve_top_k_max, retrieve + 2)

    retrieve = max(3, min(retrieve, settings.rag_retrieve_top_k_max))
    llm_k = max(1, min(llm_k, retrieve, settings.rag_llm_top_k_max))
    return retrieve, llm_k


def prune_by_similarity(
    chunks: list,
    *,
    min_score: float,
    llm_k: int,
) -> list:
    """Drop low-score chunks after merge; keep at most llm_k."""
    filtered = [c for c in chunks if getattr(c, "score", 0) >= min_score]
    filtered.sort(key=lambda c: c.score, reverse=True)
    return filtered[:llm_k]
