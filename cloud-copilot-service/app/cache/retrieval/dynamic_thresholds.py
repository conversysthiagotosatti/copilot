"""Adaptive semantic similarity thresholds by intent, module, and query shape."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config.settings import Settings
from app.rag.intent_detection import QueryIntent, detect_intent


@dataclass(frozen=True, slots=True)
class SimilarityThresholds:
    exact: float
    high: float
    partial: float
    intent: float
    text_fallback: float


def resolve_thresholds(
    query: str,
    *,
    settings: Settings,
    metadata_filters: dict[str, Any] | None = None,
    cluster_confidence: float | None = None,
) -> SimilarityThresholds:
    """Tune reuse tiers — stricter for complex/config queries, looser for simple ops."""
    base_exact = settings.rag_semantic_exact_threshold
    base_high = settings.rag_semantic_high_threshold
    base_partial = settings.rag_semantic_partial_threshold
    base_intent = settings.rag_semantic_intent_threshold
    base_text = settings.rag_semantic_text_similarity
    embed_floor = settings.rag_semantic_embedding_similarity

    if not getattr(settings, "rag_dynamic_thresholds_enabled", True):
        return SimilarityThresholds(
            exact=base_exact,
            high=base_high,
            partial=base_partial,
            intent=base_intent,
            text_fallback=base_text,
        )

    intent = detect_intent(query).intent
    module = str((metadata_filters or {}).get("module") or "both").lower()

    exact = base_exact
    high = base_high
    partial = base_partial
    intent_th = base_intent
    text = base_text

    if intent == QueryIntent.SIMPLE:
        high -= 0.02
        partial -= 0.02
        intent_th -= 0.03
    elif intent in (QueryIntent.CONFIG, QueryIntent.COMPLEX):
        high += 0.02
        partial += 0.03
        intent_th += 0.04
    elif intent == QueryIntent.TROUBLESHOOT:
        partial -= 0.01
        intent_th -= 0.02

    if module in ("vmware", "terraform", "kubernetes"):
        intent_th -= 0.02

    if cluster_confidence is not None and cluster_confidence >= 0.7:
        intent_th -= 0.02
        partial -= 0.01

    def clamp(v: float, lo: float = 0.72, hi: float = 0.99) -> float:
        return max(lo, min(hi, v))

    return SimilarityThresholds(
        exact=clamp(exact),
        high=clamp(high),
        partial=clamp(max(partial, embed_floor)),
        intent=clamp(intent_th, lo=0.75),
        text_fallback=clamp(text, lo=0.78),
    )
