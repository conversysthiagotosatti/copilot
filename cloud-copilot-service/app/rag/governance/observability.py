"""Retrieval governance Prometheus metrics."""

from __future__ import annotations

from typing import Any

from app.rag.governance.filters import chunk_allows_grounding, is_likely_generated
from app.schemas.rag import RAGChunk
from app.telemetry.metrics import metrics_registry


def record_retrieval_governance(
    chunks: list[RAGChunk],
    *,
    intent: str,
    filtered_generated: int = 0,
) -> dict[str, float]:
    if not chunks:
        metrics_registry.rag_governance_retrieval_quality.observe(0.0)
        return {
            "generated_content_ratio": 0.0,
            "authority_avg": 0.0,
            "grounding_capable_ratio": 0.0,
            "retrieval_quality": 0.0,
            "semantic_overlap": 0.0,
        }

    total = len(chunks)
    generated = sum(1 for c in chunks if is_likely_generated(c.metadata or {}))
    grounding_ok = sum(1 for c in chunks if chunk_allows_grounding(c.metadata or {}))
    scores = [float(c.score) for c in chunks]
    authorities = [
        float((c.metadata or {}).get("authority_score", 0.5)) for c in chunks
    ]
    semantic_overlap = sum(scores) / max(len(scores), 1)
    authority_avg = sum(authorities) / max(len(authorities), 1)
    grounding_ratio = grounding_ok / max(total, 1)
    gen_ratio = (generated + filtered_generated) / max(total + filtered_generated, 1)
    retrieval_quality = min(
        1.0,
        semantic_overlap * 0.45 + authority_avg * 0.35 + grounding_ratio * 0.2,
    )

    metrics_registry.rag_governance_generated_ratio.observe(gen_ratio)
    metrics_registry.rag_governance_authority_avg.observe(authority_avg)
    metrics_registry.rag_governance_grounding_capable_ratio.observe(grounding_ratio)
    metrics_registry.rag_governance_retrieval_quality.observe(retrieval_quality)
    metrics_registry.rag_governance_semantic_overlap.observe(semantic_overlap)
    metrics_registry.rag_governance_chunks.observe(total)
    metrics_registry.rag_governance_intent.labels(intent=intent).inc()

    source_counts: dict[str, int] = {}
    for c in chunks:
        meta = c.metadata or {}
        src = str(
            meta.get("governance_collection")
            or meta.get("logical_collection")
            or meta.get("document_type")
            or "unknown"
        )
        source_counts[src] = source_counts.get(src, 0) + 1
    for src, count in source_counts.items():
        metrics_registry.rag_governance_source_distribution.labels(source=src).inc(count)

    return {
        "generated_content_ratio": gen_ratio,
        "authority_avg": authority_avg,
        "grounding_capable_ratio": grounding_ratio,
        "retrieval_quality": retrieval_quality,
        "semantic_overlap": semantic_overlap,
    }
