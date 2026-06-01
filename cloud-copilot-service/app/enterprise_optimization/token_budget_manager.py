"""Authority-aware token budget — prioritizes grounding-capable chunks."""

from __future__ import annotations

from app.config.settings import Settings, get_settings
from app.rag.governance.authority_rerank import composite_authority_score
from app.rag.token_budget import apply_token_budget
from app.schemas.rag import RAGChunk


def apply_enterprise_token_budget(
    chunks: list[RAGChunk],
    *,
    query: str,
    max_tokens: int,
    max_chunks: int,
    settings: Settings | None = None,
) -> list[RAGChunk]:
    """Sort by authority composite score, then apply existing token budget logic."""
    s = settings or get_settings()
    if not chunks:
        return []
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return apply_token_budget(chunks, max_tokens=max_tokens, max_chunks=max_chunks)

    ranked = sorted(
        chunks,
        key=lambda c: composite_authority_score(c, query),
        reverse=True,
    )
    return apply_token_budget(ranked, max_tokens=max_tokens, max_chunks=max_chunks)
