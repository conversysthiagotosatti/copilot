"""Enterprise retrieval cache — exact + embedding semantic reuse, compressed context."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import UUID

from app.cache.performance_cache import (
    cache_delete_pattern,
    cache_get,
    cache_get_json,
    cache_set,
    cache_set_json,
)
from app.cache.retrieval.intent_clustering import resolve_intent_cluster
from app.cache.retrieval.keys import (
    CacheScope,
    exact_context_key,
    intent_cluster_context_key,
    normalized_context_key,
    scope_from_metadata,
    semantic_fingerprint,
)
from app.cache.retrieval.lookup import CacheLookupResult
from app.cache.retrieval.reuse_engine import LayerHit, build_lookup_result, lookup_multi_layer
from app.cache.retrieval.semantic import SemanticIndex
from app.cache.retrieval.semantic_engine import ReuseTier
from app.cache.retrieval.ttl import resolve_retrieval_ttl, semantic_index_ttl
from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.enterprise_compression import build_compressed_context_text, compress_chunks_enterprise
from app.rag.metadata_filters import filter_cache_suffix, normalize_retrieval_metadata
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)

_manager: "RetrievalCacheManager | None" = None


class RetrievalCacheManager:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def scope_from_metadata(
        self, tenant_id: UUID, metadata: dict[str, Any] | None
    ) -> CacheScope:
        return scope_from_metadata(tenant_id, metadata, self.settings)

    def _enabled(self) -> bool:
        s = self.settings
        return s.performance_cache_enabled and s.rag_retrieval_cache_enabled

    async def resolve_query_embedding(
        self, query: str, openai_api_key: str | None = None
    ) -> list[float]:
        from app.rag.embedding_cache import embed_query_cached

        return await embed_query_cached(query, self.settings, api_key=openai_api_key)

    def _cache_key_parts(
        self,
        scope: CacheScope,
        *,
        query: str,
        collection: str | None,
        metadata_filters: dict[str, Any] | None,
        tenant_id: UUID,
        retrieve_k: int,
        llm_k: int,
    ) -> tuple[str, str, str | None]:
        meta = normalize_retrieval_metadata(tenant_id, metadata_filters)
        suffix = filter_cache_suffix(meta)
        exact = exact_context_key(
            scope,
            query=query,
            collection=collection,
            filter_suffix=suffix,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
        )
        norm = normalized_context_key(
            scope,
            collection=collection,
            filter_suffix=suffix,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
            query=query,
        )
        intent_key: str | None = None
        if self.settings.rag_intent_clustering_enabled:
            cluster = resolve_intent_cluster(query)
            if cluster:
                intent_key = intent_cluster_context_key(
                    scope,
                    cluster_id=cluster.cluster_id,
                    collection=collection,
                    filter_suffix=suffix,
                    retrieve_k=retrieve_k,
                    llm_k=llm_k,
                )
        return exact, norm, intent_key

    async def get(
        self,
        tenant_id: UUID,
        query: str,
        *,
        collection: str | None = None,
        metadata_filters: dict[str, Any] | None = None,
        retrieve_k: int,
        llm_k: int,
        query_embedding: list[float] | None = None,
        openai_api_key: str | None = None,
    ) -> CacheLookupResult:
        if not self._enabled():
            return CacheLookupResult()

        s = self.settings
        t0 = time.perf_counter()
        scope = self.scope_from_metadata(tenant_id, metadata_filters)
        ctx_key, norm_key, intent_key = self._cache_key_parts(
            scope,
            query=query,
            collection=collection,
            metadata_filters=metadata_filters,
            tenant_id=tenant_id,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
        )

        embed_task: asyncio.Task[list[float]] | None = None
        if query_embedding is None and s.rag_semantic_cache_enabled:
            embed_task = asyncio.create_task(
                self.resolve_query_embedding(query, openai_api_key)
            )

        async def _read(key: str) -> Any | None:
            return await cache_get_json(key, settings=s)

        exact_payload = await _read(ctx_key)
        if exact_payload is not None:
            layer = LayerHit("exact", ctx_key, exact_payload, 1.0, ReuseTier.exact.value)
            result = build_lookup_result(layer, llm_k=llm_k, deserialize=self._deserialize)
            self._record_hit("exact", t0, similarity=1.0, tier="exact")
            return result

        if query_embedding is None and embed_task:
            try:
                query_embedding = await embed_task
            except Exception as exc:
                logger.warning("semantic_embed_lookup_failed", error=str(exc))
                query_embedding = None

        async def _read_layer(key: str) -> Any | None:
            if key.endswith(":sem:index"):
                return await cache_get(key, settings=s)
            return await _read(key)

        layer_hit = await lookup_multi_layer(
            scope=scope,
            query=query,
            query_embedding=query_embedding,
            norm_ctx_key=norm_key,
            intent_ctx_key=intent_key,
            read_fn=_read_layer,
            settings=s,
            metadata_filters=metadata_filters,
        )
        if layer_hit:
            result = build_lookup_result(
                layer_hit, llm_k=llm_k, deserialize=self._deserialize
            )
            self._record_hit(
                layer_hit.layer,
                t0,
                similarity=layer_hit.similarity,
                tier=layer_hit.tier,
            )
            metrics_registry.semantic_cache_reuse.labels(tier=layer_hit.tier).inc()
            return result

        self._record_miss(t0)
        return CacheLookupResult()

    async def set(
        self,
        tenant_id: UUID,
        query: str,
        chunks: list,
        *,
        collection: str | None = None,
        metadata_filters: dict[str, Any] | None = None,
        retrieve_k: int,
        llm_k: int,
        query_embedding: list[float] | None = None,
        openai_api_key: str | None = None,
    ) -> None:
        if not self._enabled() or not chunks:
            return

        from app.schemas.rag import RAGChunk

        s = self.settings
        if query_embedding is None and s.rag_semantic_cache_enabled:
            try:
                query_embedding = await self.resolve_query_embedding(query, openai_api_key)
            except Exception:
                query_embedding = None

        scope = self.scope_from_metadata(tenant_id, metadata_filters)
        meta = normalize_retrieval_metadata(tenant_id, metadata_filters)
        ttl = resolve_retrieval_ttl(
            collection=collection,
            document_type=meta.get("document_type"),
            settings=s,
        )

        stored, stats = self._prepare_for_cache(chunks, query=query)
        compressed_ctx = build_compressed_context_text(
            stored, max_chars=s.prompt_max_rag_chars
        )
        ctx_key, norm_key, intent_key = self._cache_key_parts(
            scope,
            query=query,
            collection=collection,
            metadata_filters=metadata_filters,
            tenant_id=tenant_id,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
        )

        cluster_id = None
        if s.rag_intent_clustering_enabled:
            match = resolve_intent_cluster(query)
            cluster_id = match.cluster_id if match else None

        payload = {
            "chunks": [c.model_dump() for c in stored],
            "compressed_context": compressed_ctx,
            "query_fp": semantic_fingerprint(query),
            "intent_cluster": cluster_id,
            "tokens_before": stats.get("tokens_before", 0),
            "tokens_after": stats.get("tokens_after", 0),
            "compression_ratio": stats.get("ratio", 0.0),
        }
        await cache_set_json(ctx_key, payload, ttl_seconds=ttl, settings=s)
        await cache_set_json(norm_key, payload, ttl_seconds=ttl, settings=s)
        if intent_key:
            await cache_set_json(intent_key, payload, ttl_seconds=ttl, settings=s)

        if s.rag_semantic_cache_enabled and query_embedding:
            index = SemanticIndex(scope)
            idx_ttl = semantic_index_ttl(s)

            async def _read_idx(key: str) -> str | None:
                return await cache_get(key, settings=s)

            async def _write_idx(key: str, value: str, ttl_seconds: int) -> None:
                await cache_set(key, value, ttl_seconds=ttl_seconds, settings=s)

            await index.register(
                query=query,
                ctx_key=ctx_key,
                embedding=query_embedding,
                read_index=_read_idx,
                write_index=_write_idx,
                ttl_seconds=idx_ttl,
            )

        if stats.get("tokens_before", 0) > stats.get("tokens_after", 0):
            metrics_registry.retrieval_tokens_saved.inc(
                stats["tokens_before"] - stats["tokens_after"]
            )

    def _prepare_for_cache(self, chunks: list, *, query: str) -> tuple[list, dict[str, Any]]:
        from app.schemas.rag import RAGChunk

        s = self.settings
        rag_chunks = [c if isinstance(c, RAGChunk) else RAGChunk.model_validate(c) for c in chunks]
        if s.rag_enterprise_compression_enabled:
            return compress_chunks_enterprise(
                rag_chunks,
                query=query,
                max_chars=s.prompt_max_rag_chars,
                max_chunks=s.rag_llm_top_k,
                target_ratio=s.rag_compression_target_ratio,
                settings=s,
            )
        from app.rag.context_compression import compress_chunks_for_llm

        return compress_chunks_for_llm(
            rag_chunks,
            max_chars=s.prompt_max_rag_chars,
            max_chunks=s.rag_llm_top_k,
        )

    @staticmethod
    def _deserialize(payload: Any) -> list:
        from app.schemas.rag import RAGChunk

        if isinstance(payload, dict) and "chunks" in payload:
            raw = payload["chunks"]
        elif isinstance(payload, list):
            raw = payload
        else:
            return []
        return [RAGChunk.model_validate(c) for c in raw]

    def _record_hit(
        self,
        layer: str,
        t0: float,
        *,
        similarity: float,
        tier: str,
    ) -> None:
        elapsed = time.perf_counter() - t0
        metrics_registry.cache_ops.labels(layer="rag", result="hit").inc()
        metrics_registry.retrieval_cache_ops.labels(layer=layer, result="hit").inc()
        metrics_registry.retrieval_cache_latency.labels(result="hit").observe(elapsed)
        metrics_registry.redis_cache_latency.observe(elapsed)
        metrics_registry.qdrant_queries_saved.inc()
        metrics_registry.semantic_similarity_score.observe(similarity)

    def _record_miss(self, t0: float) -> None:
        elapsed = time.perf_counter() - t0
        metrics_registry.cache_ops.labels(layer="rag", result="miss").inc()
        metrics_registry.retrieval_cache_ops.labels(layer="miss", result="miss").inc()
        metrics_registry.retrieval_cache_latency.labels(result="miss").observe(elapsed)


def get_retrieval_cache(settings: Settings | None = None) -> RetrievalCacheManager:
    global _manager
    if settings is not None:
        return RetrievalCacheManager(settings=settings)
    if _manager is None:
        _manager = RetrievalCacheManager()
    return _manager
