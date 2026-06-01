"""Source authority ranking after hybrid retrieval."""

from __future__ import annotations

from typing import Any

from app.schemas.rag import RAGChunk


def _f(meta: dict[str, Any], key: str, default: float) -> float:
    try:
        return float(meta.get(key, default))
    except (TypeError, ValueError):
        return default


def composite_authority_score(chunk: RAGChunk, query: str) -> float:
    meta = chunk.metadata or {}
    semantic = max(0.0, min(1.0, float(chunk.score)))
    authority = max(0.0, min(1.0, _f(meta, "authority_score", 0.5)))
    technical = max(0.0, min(1.0, _f(meta, "technical_depth", 0.7)))
    grounding = max(0.0, min(1.0, _f(meta, "grounding_score", 1.0 if meta.get("allow_grounding") else 0.0)))
    if meta.get("allow_grounding") is False:
        grounding = 0.0
    return (
        semantic * 0.4
        + authority * 0.3
        + technical * 0.2
        + grounding * 0.1
    )


def rerank_chunks(chunks: list[RAGChunk], query: str, *, top_k: int | None = None) -> list[RAGChunk]:
    if not chunks:
        return []
    ranked = sorted(
        chunks,
        key=lambda c: composite_authority_score(c, query),
        reverse=True,
    )
    if top_k is not None and top_k > 0:
        return ranked[:top_k]
    return ranked
