"""Pre-LLM context optimization — dedup, authority, compression."""

from __future__ import annotations

from typing import Any

from app.config.settings import Settings, get_settings
from app.rag.enterprise_compression import compress_chunks_enterprise, semantic_deduplicate_chunks
from app.rag.governance.authority_rerank import rerank_chunks
from app.rag.governance.filters import chunk_allows_grounding
from app.schemas.rag import RAGChunk
from app.enterprise_optimization.metrics import record_optimization_stats


def compress_context(chunks: list[RAGChunk], query: str, *, settings: Settings | None = None) -> list[RAGChunk]:
    """Public API: optimize chunks before LLM grounding."""
    optimized, _ = optimize_chunks_for_llm(chunks, query=query, settings=settings)
    return optimized


def optimize_chunks_for_llm(
    chunks: list[RAGChunk],
    *,
    query: str,
    settings: Settings | None = None,
    llm_k: int | None = None,
) -> tuple[list[RAGChunk], dict[str, Any]]:
    s = settings or get_settings()
    if not chunks or not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return chunks, {}

    stats: dict[str, Any] = {"chunks_in": len(chunks)}
    working = list(chunks)

    if getattr(s, "runtime_semantic_dedup_enabled", True):
        before = len(working)
        working = semantic_deduplicate_chunks(
            working,
            jaccard_threshold=float(getattr(s, "runtime_dedup_jaccard_threshold", 0.72)),
        )
        stats["dedup_removed"] = before - len(working)

    if getattr(s, "rag_governance_enabled", True):
        grounded = [c for c in working if chunk_allows_grounding(c.metadata or {})]
        if grounded:
            working = grounded
        working = rerank_chunks(working, query, top_k=llm_k)

    max_chunks = llm_k or s.rag_llm_top_k
    if getattr(s, "runtime_pre_llm_compression_enabled", True) and working:
        compressed, comp_stats = compress_chunks_enterprise(
            working,
            query=query,
            max_chars=s.prompt_max_rag_chars,
            max_chunks=max_chunks,
            target_ratio=float(
                getattr(s, "runtime_compression_target_ratio", s.rag_compression_target_ratio)
            ),
            settings=s,
        )
        working = compressed
        stats.update(comp_stats)
        if comp_stats.get("tokens_before"):
            tb = int(comp_stats["tokens_before"])
            ta = int(comp_stats.get("tokens_after", tb))
            if tb > 0:
                stats["token_reduction_ratio"] = max(0.0, 1.0 - ta / tb)
                stats["compression_ratio"] = stats["token_reduction_ratio"]

    if getattr(s, "rag_token_budget_enabled", True) and working:
        from app.enterprise_optimization.token_budget_manager import apply_enterprise_token_budget

        max_tokens = int(s.prompt_max_total_tokens * s.rag_token_budget_rag_pct / 100)
        before_tb = len(working)
        working = apply_enterprise_token_budget(
            working,
            query=query,
            max_tokens=max_tokens,
            max_chunks=max_chunks,
            settings=s,
        )
        stats["token_budget_chunks"] = f"{before_tb}->{len(working)}"

    stats["chunks_out"] = len(working)
    record_optimization_stats(stats)
    return working, stats
