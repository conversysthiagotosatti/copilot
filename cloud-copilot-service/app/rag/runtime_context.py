"""Build RAG context text with cache-aware compression skip and token budgeting."""

from __future__ import annotations

from typing import Any

from app.cache.retrieval.lookup import CacheLookupResult
from app.config.settings import Settings, get_settings
from app.prompts.optimizer import optimize_rag_context
from app.rag.enterprise_compression import build_compressed_context_text, compress_chunks_enterprise
from app.rag.token_budget import apply_token_budget
from app.schemas.rag import RAGChunk
from app.telemetry.metrics import metrics_registry


def build_rag_context_for_chat(
    chunks: list[RAGChunk],
    *,
    query: str,
    lookup: CacheLookupResult,
    settings: Settings | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    Prefer pre-compressed cache context on hit; otherwise compress + token budget.
    Returns (context_text, stats).
    """
    s = settings or get_settings()
    stats: dict[str, Any] = {"from_cache": lookup.hit, "layer": lookup.cache_layer}
    if chunks:
        stats["retrieval_quality"] = round(
            sum(c.score for c in chunks) / max(len(chunks), 1), 3
        )

    if lookup.hit and lookup.compressed_context:
        metrics_registry.context_compression_ratio.observe(1.0)
        stats["skipped_compression"] = True
        return lookup.compressed_context[: s.prompt_max_rag_chars], stats

    working = list(chunks)
    if s.rag_token_budget_enabled and working:
        max_tokens = int(s.prompt_max_total_tokens * s.rag_token_budget_rag_pct / 100)
        before = len(working)
        working = apply_token_budget(
            working,
            max_tokens=max_tokens,
            max_chunks=s.rag_llm_top_k,
        )
        stats["token_budget_chunks"] = f"{before}->{len(working)}"

    if s.rag_enterprise_compression_enabled and working:
        compressed, comp_stats = compress_chunks_enterprise(
            working,
            query=query,
            max_chars=s.prompt_max_rag_chars,
            max_chunks=s.rag_llm_top_k,
            target_ratio=s.rag_compression_target_ratio,
            settings=s,
        )
        stats.update(comp_stats)
        if comp_stats.get("ratio") is not None:
            metrics_registry.context_compression_ratio.observe(
                max(0.0, min(1.0, float(comp_stats["ratio"])))
            )
        text = build_compressed_context_text(compressed, max_chars=s.prompt_max_rag_chars)
        if getattr(s, "runtime_source_attribution_enabled", True):
            from app.enterprise_optimization.attribution import build_attribution_footer

            text = (text + build_attribution_footer(working))[: s.prompt_max_rag_chars]
        return text, stats

    text = optimize_rag_context(
        [(c.text, c.score) for c in working],
        max_chars=s.prompt_max_rag_chars,
        max_chunks=s.rag_llm_top_k,
    )
    if getattr(s, "runtime_source_attribution_enabled", True):
        from app.enterprise_optimization.attribution import build_attribution_footer

        text = (text + build_attribution_footer(working))[: s.prompt_max_rag_chars]
    return text, stats
