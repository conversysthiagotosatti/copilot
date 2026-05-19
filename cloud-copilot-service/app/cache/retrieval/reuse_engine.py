"""Multi-layer retrieval reuse: exact → normalized → semantic → intent cluster."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.cache.retrieval.dynamic_thresholds import resolve_thresholds
from app.cache.retrieval.intent_clustering import IntentClusterMatch, resolve_intent_cluster
from app.cache.retrieval.keys import CacheScope
from app.cache.retrieval.lookup import CacheLookupResult
from app.cache.retrieval.semantic import SemanticIndex
from app.cache.retrieval.semantic_engine import ReuseTier
from app.config.settings import Settings
from app.telemetry.metrics import metrics_registry

ReadFn = Callable[[str], Awaitable[Any | None]]


@dataclass(frozen=True, slots=True)
class LayerHit:
    layer: str
    cache_key: str
    payload: Any
    similarity: float
    tier: str
    intent_cluster: str | None = None


async def lookup_multi_layer(
    *,
    scope: CacheScope,
    query: str,
    query_embedding: list[float] | None,
    norm_ctx_key: str,
    intent_ctx_key: str | None,
    read_fn: ReadFn,
    settings: Settings,
    metadata_filters: dict[str, Any] | None,
) -> LayerHit | None:
    """Layers 2–4 after exact miss."""

    cluster: IntentClusterMatch | None = None
    if settings.rag_intent_clustering_enabled:
        cluster = resolve_intent_cluster(query)

    thresholds = resolve_thresholds(
        query,
        settings=settings,
        metadata_filters=metadata_filters,
        cluster_confidence=cluster.confidence if cluster else None,
    )

    norm_payload = await read_fn(norm_ctx_key)
    if norm_payload is not None:
        metrics_registry.cache_layer_hits.labels(layer="normalized").inc()
        return LayerHit("normalized", norm_ctx_key, norm_payload, 0.98, ReuseTier.high.value)

    if settings.rag_semantic_cache_enabled:
        index = SemanticIndex(scope)
        match = await index.find_similar(
            query,
            embedding=query_embedding,
            partial_threshold=thresholds.partial,
            high_threshold=thresholds.high,
            exact_threshold=thresholds.exact,
            text_fallback_threshold=thresholds.text_fallback,
            intent_threshold=thresholds.intent,
            get_entry_fn=read_fn,
        )
        if match:
            payload = await read_fn(match.cache_key)
            if payload is not None:
                metrics_registry.cache_layer_hits.labels(layer="semantic").inc()
                return LayerHit(
                    "semantic",
                    match.cache_key,
                    payload,
                    match.score,
                    match.tier.value,
                )

    if cluster and intent_ctx_key and settings.rag_intent_clustering_enabled:
        intent_payload = await read_fn(intent_ctx_key)
        if intent_payload is not None:
            metrics_registry.intent_cluster_reuse.labels(cluster_id=cluster.cluster_id).inc()
            metrics_registry.cache_layer_hits.labels(layer="intent_cluster").inc()
            return LayerHit(
                "intent_cluster",
                intent_ctx_key,
                intent_payload,
                cluster.confidence,
                ReuseTier.intent.value,
                intent_cluster=cluster.cluster_id,
            )

    return None


def build_lookup_result(
    hit: LayerHit,
    *,
    llm_k: int,
    deserialize,
) -> CacheLookupResult:
    chunks = deserialize(hit.payload)
    tier = hit.tier
    if tier in (ReuseTier.partial.value, ReuseTier.intent.value) and len(chunks) > 1:
        chunks = chunks[: max(1, llm_k // 2)]
    compressed = None
    if isinstance(hit.payload, dict):
        compressed = hit.payload.get("compressed_context")
    hit_type = "exact" if hit.layer in ("exact", "normalized") else "semantic"
    return CacheLookupResult(
        chunks=chunks,
        hit_type=hit_type,  # type: ignore[arg-type]
        similarity_score=hit.similarity,
        reuse_tier=tier,
        compressed_context=compressed,
        cache_layer=hit.layer,
        intent_cluster=hit.intent_cluster,
    )
