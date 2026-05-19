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
        retrieve_k, llm_k = resolve_top_k(
            settings=s,
            intent=intent_result.intent,
            query=query,
            metadata=metadata_filters,
        )

        meta_norm = normalize_retrieval_metadata(tenant_id, metadata_filters)
        collections = resolve_search_collections(tenant_id, collection, s)
        if not collections:
            metrics_registry.rag_empty_retrievals.inc()
            return []

        q = (query or "").strip()
        hints = (context_hints or "").strip()[:4000]

        def search_one(search_query: str) -> list[RAGChunk]:
            jobs = [
                (
                    coll,
                    lambda c=coll, sq=search_query: semantic_search_filtered(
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
            if s.rag_hybrid_enabled and chunks:
                t_h = time.perf_counter()
                chunks = hybrid_merge_chunks(
                    chunks,
                    search_query,
                    rrf_k=s.rag_hybrid_rrf_k,
                    keyword_weight=s.rag_hybrid_keyword_weight,
                )
                metrics_registry.rag_rerank_latency.observe(time.perf_counter() - t_h)

            return chunks

        if hints and multi_query:
            batch_a = search_one(q)
            batch_b = search_one(f"{q}\n{hints[:2000]}")
            chunks = deduplicate_chunks(batch_a + batch_b)
            chunks.sort(key=lambda c: c.score, reverse=True)
        elif hints:
            chunks = search_one(f"{q}\n{hints[:2000]}")
        else:
            chunks = search_one(q)

        chunks = prune_by_similarity(chunks, min_score=s.rag_min_score, llm_k=llm_k)

        if s.rag_token_budget_enabled and chunks:
            max_tokens = int(s.prompt_max_total_tokens * s.rag_token_budget_rag_pct / 100)
            chunks = apply_token_budget(
                chunks,
                max_tokens=max_tokens,
                max_chunks=llm_k,
            )

        if s.rag_context_compression_enabled:
            if s.rag_enterprise_compression_enabled:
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
