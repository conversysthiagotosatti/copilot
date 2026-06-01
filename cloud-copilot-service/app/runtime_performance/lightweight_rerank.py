"""Lightweight rerank — score top-N only, no cross-encoder."""

from __future__ import annotations

from app.schemas.rag import RAGChunk


def lightweight_rerank_top(
    chunks: list[RAGChunk],
    query: str,
    *,
    top_k: int,
    candidate_pool: int = 10,
) -> list[RAGChunk]:
    if not chunks:
        return []
    pool = sorted(chunks, key=lambda c: c.score, reverse=True)[:candidate_pool]
    q_low = (query or "").lower()
    q_terms = {t for t in q_low.split() if len(t) > 2}

    def _score(c: RAGChunk) -> float:
        base = float(c.score)
        text = (c.text or "").lower()
        overlap = sum(1 for t in q_terms if t in text) / max(len(q_terms), 1)
        meta = c.metadata or {}
        auth = float(meta.get("authority_score", 0.5))
        return base * 0.6 + overlap * 0.25 + auth * 0.15

    ranked = sorted(pool, key=_score, reverse=True)
    return ranked[:top_k]
