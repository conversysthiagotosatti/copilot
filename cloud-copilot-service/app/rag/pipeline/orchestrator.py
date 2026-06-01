"""Optimized RAG pipeline orchestrator."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.context_compression import compress_chunks_for_llm
from app.rag.enterprise_compression import compress_chunks_enterprise
from app.rag.token_budget import apply_token_budget
from app.rag.dynamic_top_k import prune_by_similarity, resolve_top_k
from app.rag.hybrid_retrieval import hybrid_merge_chunks
from app.rag.intent_detection import detect_intent
from app.rag.collection_resolver import resolve_search_collections
from app.rag.metadata_filters import filter_cache_suffix, normalize_retrieval_metadata
from app.rag.performance import (
    deduplicate_chunks,
    merge_and_rerank,
    parallel_similarity_search,
    retrieval_cache_key,
)
from app.rag.qdrant_search import semantic_search_filtered
from app.schemas.rag import RAGChunk
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)


class RAGPipeline:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def retrieve_sync(
        self,
        tenant_id: UUID,
        query: str,
        *,
        collection: str | None = None,
        metadata_filters: dict[str, Any] | None = None,
        context_hints: str | None = None,
        multi_query: bool = False,
        openai_api_key: str | None = None,
    ) -> list[RAGChunk]:
        settings = self.settings
        s = settings
        t0 = time.perf_counter()

        intent_result = detect_intent(query)
        q = (query or "").strip()
        top_k_stats: dict[str, object] = {}
        gov_stats: dict[str, object] = {}
        meta_raw = dict(metadata_filters or {})
        if getattr(s, "runtime_enterprise_optimization_enabled", True):
            from app.enterprise_optimization.top_k import resolve_enterprise_top_k

            retrieve_k, llm_k, top_k_stats = resolve_enterprise_top_k(
                settings=s,
                query=q,
                metadata=metadata_filters,
                intent=intent_result.intent,
            )
        else:
            retrieve_k, llm_k = resolve_top_k(
                settings=s,
                intent=intent_result.intent,
                query=q,
                metadata=metadata_filters,
            )

        perf_plan = None
        if getattr(s, "runtime_performance_enabled", True):
            from app.runtime_performance.pipeline import resolve_pipeline_plan

            perf_plan = resolve_pipeline_plan(
                q,
                meta_raw,
                settings=s,
                base_retrieve_k=retrieve_k,
                base_llm_k=llm_k,
            )
            retrieve_k = perf_plan.retrieve_k
            llm_k = min(perf_plan.llm_k, perf_plan.max_chunks)
            meta_raw["pipeline_mode"] = perf_plan.mode
            top_k_stats = {**top_k_stats, "pipeline_mode": perf_plan.mode, "retrieve_k": retrieve_k, "llm_k": llm_k}

        search_query = q
        expand_ok = getattr(s, "runtime_query_expansion_enabled", True)
        if perf_plan is not None:
            expand_ok = perf_plan.query_expansion_enabled
        if expand_ok:
            from app.enterprise_optimization.query_expansion import expand_query_for_retrieval

            search_query = expand_query_for_retrieval(q, settings=s)
        meta_norm = normalize_retrieval_metadata(tenant_id, metadata_filters)
        if meta_raw.get("rag_regeneration_boost"):
            retrieve_k = max(retrieve_k, int(retrieve_k * 1.5), 12)
            llm_k = max(llm_k, retrieve_k)
        collections = resolve_search_collections(
            tenant_id,
            collection,
            s,
            query=q,
            metadata=meta_raw,
        )
        if not collections:
            metrics_registry.rag_empty_retrievals.inc()
            return []
        hints = (context_hints or "").strip()[:4000]

        def search_one(sq: str) -> list[RAGChunk]:
            jobs = [
                (
                    coll,
                    lambda c=coll, sq=sq: semantic_search_filtered(
                        collection_name=c,
                        tenant_id=tenant_id,
                        query=sq,
                        limit=retrieve_k,
                        settings=s,
                        metadata_filters=meta_norm,
                        openai_api_key=openai_api_key,
                        score_threshold=s.rag_min_score,
                    ),
                )
                for coll in collections
            ]
            # Qdrant local (path=) nao suporta bem buscas concorrentes no mesmo processo.
            from app.rag.qdrant_client import effective_qdrant_mode

            parallel_ok = (
                s.rag_parallel_collection_search
                and len(jobs) > 1
                and effective_qdrant_mode(s) == "server"
            )
            if parallel_ok:
                batches = parallel_similarity_search(
                    jobs, max_workers=s.rag_parallel_max_workers
                )
            else:
                batches = [fn() for _, fn in jobs]

            chunks = merge_and_rerank(
                batches,
                retrieve_k=retrieve_k,
                llm_k=retrieve_k,
                min_score=s.rag_min_score,
            )

            if perf_plan and perf_plan.early_authority_filter and chunks:
                from app.runtime_performance.early_filter import early_authority_filter

                chunks = early_authority_filter(chunks, min_score=s.rag_min_score)

            hybrid_on = s.rag_hybrid_enabled
            cross_on = bool(
                getattr(s, "rag_cross_encoder_rerank_enabled", False) or s.rag_semantic_rerank_enabled
            )
            if perf_plan is not None:
                hybrid_on = perf_plan.hybrid_enabled
                cross_on = perf_plan.cross_encoder_enabled

            if hybrid_on and chunks:
                t_h = time.perf_counter()
                if getattr(s, "rag_premium_retrieval_enabled", False):
                    from app.rag.retrieval.hybrid_search import hybrid_search_chunks

                    chunks = hybrid_search_chunks(
                        chunks,
                        search_query,
                        rrf_k=s.rag_hybrid_rrf_k,
                        keyword_weight=s.rag_hybrid_keyword_weight,
                    )
                else:
                    chunks = hybrid_merge_chunks(
                        chunks,
                        search_query,
                        rrf_k=s.rag_hybrid_rrf_k,
                        keyword_weight=s.rag_hybrid_keyword_weight,
                    )
                metrics_registry.rag_rerank_latency.observe(time.perf_counter() - t_h)

            if getattr(s, "runtime_enterprise_optimization_enabled", True) and chunks:
                from app.enterprise_optimization.retrieval_boost import (
                    apply_enterprise_retrieval_boost,
                )

                chunks = apply_enterprise_retrieval_boost(chunks, search_query, settings=s)

            if perf_plan and perf_plan.lightweight_rerank_only and chunks:
                from app.runtime_performance.lightweight_rerank import lightweight_rerank_top

                chunks = lightweight_rerank_top(chunks, search_query, top_k=llm_k)
            elif chunks and cross_on:
                from app.rag.reranking.cross_encoder import cross_encoder_rerank

                chunks = cross_encoder_rerank(
                    search_query,
                    chunks,
                    settings=s,
                    top_k=llm_k,
                    api_key=openai_api_key,
                )

            if perf_plan and perf_plan.mmr_enabled and chunks:
                from app.runtime_performance.mmr import mmr_select

                chunks = mmr_select(chunks, search_query, k=llm_k)

            if getattr(s, "rag_premium_hierarchical_retrieval", False) and chunks and (
                perf_plan is None or perf_plan.mode == "deep"
            ):
                from app.rag.retrieval.hierarchical import attach_parent_context

                chunks = attach_parent_context(chunks, s)

            return chunks

        multi_ok = multi_query
        if perf_plan is not None:
            multi_ok = perf_plan.multi_query_enabled and multi_query
        if hints and multi_ok:
            batch_a = search_one(search_query)
            batch_b = search_one(f"{search_query}\n{hints[:2000]}")
            chunks = deduplicate_chunks(batch_a + batch_b)
            chunks.sort(key=lambda c: c.score, reverse=True)
        elif hints:
            chunks = search_one(f"{search_query}\n{hints[:2000]}")
        else:
            chunks = search_one(search_query)

        chunks = prune_by_similarity(chunks, min_score=s.rag_min_score, llm_k=llm_k)

        if s.rag_token_budget_enabled and chunks:
            max_tokens = int(s.prompt_max_total_tokens * s.rag_token_budget_rag_pct / 100)
            if perf_plan is not None:
                max_tokens = min(max_tokens, perf_plan.max_context_tokens)
                llm_k = min(llm_k, perf_plan.max_chunks)
            chunks = apply_token_budget(
                chunks,
                max_tokens=max_tokens,
                max_chunks=llm_k,
            )

        chunks_before_compress = len(chunks)
        if s.rag_context_compression_enabled:
            premium_comp = getattr(s, "rag_premium_semantic_compression", False)
            if perf_plan is not None:
                premium_comp = perf_plan.premium_compression
            if premium_comp:
                from app.rag.compression.semantic import compress_context_semantic

                chunks, stats = compress_context_semantic(
                    chunks,
                    q,
                    max_chunks=llm_k,
                    max_chars=s.prompt_max_rag_chars,
                    min_score=s.rag_min_score,
                )
            elif s.rag_enterprise_compression_enabled:
                chunks, stats = compress_chunks_enterprise(
                    chunks,
                    query=q,
                    max_chars=s.prompt_max_rag_chars,
                    max_chunks=llm_k,
                    target_ratio=s.rag_compression_target_ratio,
                    settings=s,
                )
            else:
                chunks, stats = compress_chunks_for_llm(
                    chunks,
                    max_chars=s.prompt_max_rag_chars,
                    max_chunks=llm_k,
                )
            if stats.get("tokens_before", 0) > 0:
                ratio = stats.get("ratio")
                if ratio is None:
                    ratio = 1.0 - (stats["tokens_after"] / max(stats["tokens_before"], 1))
                metrics_registry.rag_token_reduction.observe(max(0.0, min(1.0, ratio)))

        if getattr(s, "rag_governance_enabled", True):
            from app.rag.governance.retrieval import apply_governance_to_chunks

            grounding_only = bool(meta_raw.get("rag_grounding_only"))
            chunks, gov_stats = apply_governance_to_chunks(
                chunks,
                query=q,
                metadata=meta_raw,
                settings=s,
                grounding_only=grounding_only,
                llm_k=llm_k,
            )

        if getattr(s, "runtime_enterprise_optimization_enabled", True):
            from app.enterprise_optimization.context_optimizer import optimize_chunks_for_llm

            chunks, opt_stats = optimize_chunks_for_llm(
                chunks, query=q, settings=s, llm_k=llm_k
            )
            gov_stats = {**gov_stats, **opt_stats, **top_k_stats}
            if chunks_before_compress and len(chunks) < chunks_before_compress:
                from app.runtime_performance.metrics import record_context_reduction

                record_context_reduction(1.0 - len(chunks) / max(chunks_before_compress, 1))
        elif top_k_stats:
            gov_stats = {**gov_stats, **top_k_stats}

        for c in chunks[:5]:
            metrics_registry.rag_similarity_score.observe(c.score)

        elapsed = time.perf_counter() - t0
        metrics_registry.rag_pipeline_latency.observe(elapsed)
        metrics_registry.rag_chunks_returned.observe(len(chunks))
        if not chunks:
            metrics_registry.rag_empty_retrievals.inc()

        logger.info(
            "rag_pipeline_complete",
            tenant_id=str(tenant_id),
            intent=intent_result.intent.value,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
            collections=len(collections),
            chunks=len(chunks),
            latency_ms=int(elapsed * 1000),
            governance=gov_stats if getattr(s, "rag_governance_enabled", True) else None,
        )
        return chunks


def pipeline_cache_key(
    tenant_id: UUID,
    query: str,
    collection: str | None,
    metadata_filters: dict[str, Any] | None,
    retrieve_k: int,
    llm_k: int,
) -> str:
    meta = normalize_retrieval_metadata(tenant_id, metadata_filters)
    suffix = filter_cache_suffix(meta)
    return retrieval_cache_key(
        str(tenant_id),
        query,
        f"{collection or '*'}:{suffix}",
        retrieve_k,
        llm_k,
    )


def retrieve_via_pipeline(
    tenant_id: UUID,
    query: str,
    *,
    collection: str | None = None,
    metadata_filters: dict[str, Any] | None = None,
    context_hints: str | None = None,
    multi_query: bool = False,
    openai_api_key: str | None = None,
    settings: Settings | None = None,
) -> list[RAGChunk]:
    return RAGPipeline(settings=settings).retrieve_sync(
        tenant_id,
        query,
        collection=collection,
        metadata_filters=metadata_filters,
        context_hints=context_hints,
        multi_query=multi_query,
        openai_api_key=openai_api_key,
    )
