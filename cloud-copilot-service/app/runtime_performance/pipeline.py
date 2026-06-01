"""Fast vs Deep pipeline plan resolver."""

from __future__ import annotations

from typing import Any

from app.config.settings import Settings, get_settings
from app.controlled_reasoning.classifier import classify_response_type
from app.runtime_performance.complexity import classify_complexity
from app.runtime_performance.metrics import record_pipeline_mode
from app.runtime_performance.types import PipelinePlan

_FAST_TOP_K = 3
_ARCH_TOP_K = 6
_DEEP_TOP_K = 8


def is_performance_layer_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(getattr(s, "runtime_performance_enabled", True))


def resolve_pipeline_plan(
    query: str,
    metadata: dict[str, Any] | None = None,
    *,
    settings: Settings | None = None,
    base_retrieve_k: int | None = None,
    base_llm_k: int | None = None,
) -> PipelinePlan:
    s = settings or get_settings()
    meta = dict(metadata or {})
    mode = classify_complexity(query, metadata=meta) if is_performance_layer_enabled(s) else "deep"
    record_pipeline_mode(mode)

    response_type = str(meta.get("response_type") or classify_response_type(query, metadata=meta))

    if mode == "fast":
        rk = _FAST_TOP_K
        lk = _FAST_TOP_K
        if response_type == "architecture":
            rk, lk = 4, 4
        return PipelinePlan(
            mode="fast",
            retrieve_k=rk,
            llm_k=lk,
            max_context_tokens=int(getattr(s, "runtime_perf_fast_max_tokens", 4000)),
            max_chunks=int(getattr(s, "runtime_perf_fast_max_chunks", 4)),
            hybrid_enabled=False,
            cross_encoder_enabled=False,
            semantic_rerank_enabled=False,
            query_expansion_enabled=False,
            multi_query_enabled=False,
            premium_compression=False,
            governance_full=False,
            lightweight_rerank_only=True,
            mmr_enabled=True,
            early_authority_filter=True,
        )

    rk = base_retrieve_k or int(getattr(s, "rag_retrieve_top_k", 8))
    lk = base_llm_k or int(getattr(s, "rag_llm_top_k", 5))
    if response_type == "architecture":
        rk = max(rk, _ARCH_TOP_K)
        lk = max(lk, min(_ARCH_TOP_K, rk))
    elif response_type in ("sizing", "recommendation", "troubleshooting"):
        rk = max(rk, 6)
        lk = max(lk, 5)
    else:
        rk = max(rk, _DEEP_TOP_K)
        lk = max(lk, min(_DEEP_TOP_K, rk))

    return PipelinePlan(
        mode="deep",
        retrieve_k=rk,
        llm_k=lk,
        max_context_tokens=int(s.prompt_max_total_tokens),
        max_chunks=int(getattr(s, "runtime_perf_deep_max_chunks", 8)),
        hybrid_enabled=bool(s.rag_hybrid_enabled),
        cross_encoder_enabled=bool(
            getattr(s, "rag_cross_encoder_rerank_enabled", False) or s.rag_semantic_rerank_enabled
        ),
        semantic_rerank_enabled=bool(s.rag_semantic_rerank_enabled),
        query_expansion_enabled=bool(getattr(s, "runtime_query_expansion_enabled", True)),
        multi_query_enabled=True,
        premium_compression=bool(getattr(s, "rag_premium_semantic_compression", False)),
        governance_full=True,
        lightweight_rerank_only=False,
        mmr_enabled=True,
        early_authority_filter=True,
    )
