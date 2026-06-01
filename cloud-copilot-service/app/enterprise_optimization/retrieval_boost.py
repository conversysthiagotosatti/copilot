"""Hybrid retrieval boost — authority weighting without changing collection isolation."""

from __future__ import annotations

from app.config.settings import Settings, get_settings
from app.schemas.rag import RAGChunk

_HIGH_AUTHORITY = frozenset(
    {
        "official_docs",
        "enterprise_docs",
        "architecture_guides",
        "product_catalog",
    }
)
_LOW_AUTHORITY = frozenset(
    {
        "generated",
        "chat_history",
        "low_authority",
        "scratch",
    }
)


def apply_enterprise_retrieval_boost(
    chunks: list[RAGChunk],
    query: str,
    *,
    settings: Settings | None = None,
) -> list[RAGChunk]:
    """Re-score chunks after hybrid merge; official/enterprise sources rank higher."""
    s = settings or get_settings()
    if not chunks or not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return chunks

    boosted: list[RAGChunk] = []
    for c in chunks:
        meta = c.metadata or {}
        coll = str(
            meta.get("governance_collection")
            or meta.get("logical_collection")
            or meta.get("source_type")
            or ""
        ).lower()
        delta = 0.0
        if coll in _HIGH_AUTHORITY or meta.get("is_official"):
            delta = 0.12
        elif coll in _LOW_AUTHORITY or meta.get("low_authority"):
            delta = -0.1
        elif float(meta.get("authority_score", 0.5)) >= 0.85:
            delta = 0.06

        score = max(0.0, min(1.0, float(c.score) + delta))
        boosted.append(
            RAGChunk(id=c.id, text=c.text, score=score, metadata=dict(meta))
        )

    boosted.sort(key=lambda x: x.score, reverse=True)
    return boosted
