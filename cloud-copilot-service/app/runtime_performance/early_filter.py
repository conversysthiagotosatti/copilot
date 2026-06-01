"""Early metadata / authority filtering before expensive rerank."""

from __future__ import annotations

from app.schemas.rag import RAGChunk

_PRIORITY_COLLECTIONS = (
    "official_docs",
    "enterprise_docs",
    "architecture_guides",
    "product_catalog",
)


def early_authority_filter(
    chunks: list[RAGChunk],
    *,
    min_score: float,
    prefer_authoritative: bool = True,
) -> list[RAGChunk]:
    if not chunks:
        return []
    filtered = [c for c in chunks if float(c.score) >= min_score]
    if not filtered:
        filtered = sorted(chunks, key=lambda x: x.score, reverse=True)[: max(3, len(chunks) // 2)]

    if not prefer_authoritative:
        return filtered

    def _rank(c: RAGChunk) -> tuple[int, float]:
        meta = c.metadata or {}
        coll = str(
            meta.get("governance_collection")
            or meta.get("logical_collection")
            or ""
        ).lower()
        try:
            pri = _PRIORITY_COLLECTIONS.index(coll) if coll in _PRIORITY_COLLECTIONS else 99
        except ValueError:
            pri = 99
        return (pri, -float(c.score))

    return sorted(filtered, key=_rank)
