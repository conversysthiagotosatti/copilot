"""Cache invalidation — ingest/purge hooks and optional Kafka events."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.cache.performance_cache import cache_delete_pattern
from app.cache.retrieval.keys import CacheScope, invalidation_pattern, scope_from_metadata
from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)


async def invalidate_retrieval_scope(
    tenant_id: UUID,
    metadata: dict[str, Any] | None = None,
    *,
    settings: Settings | None = None,
) -> int:
    """Delete all retrieval cache keys for tenant scope (module/provider/env)."""
    scope = scope_from_metadata(tenant_id, metadata, settings)
    pattern = invalidation_pattern(scope)
    deleted = await cache_delete_pattern(pattern, settings=settings)
    metrics_registry.retrieval_cache_invalidations.inc()
    logger.info(
        "retrieval_cache_invalidated",
        tenant_id=str(tenant_id),
        pattern=pattern,
        keys_deleted=deleted,
    )
    return deleted


async def invalidate_on_document_change(
    tenant_id: UUID,
    document_id: str,
    *,
    collection: str | None = None,
    metadata: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> int:
    """Invalidate tenant retrieval cache when documents change."""
    return await invalidate_retrieval_scope(tenant_id, metadata, settings=settings)


async def publish_cache_invalidation_event(
    tenant_id: UUID,
    *,
    document_id: str | None = None,
    collection: str | None = None,
    kafka_producer: Any | None = None,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    if not s.kafka_enabled or kafka_producer is None:
        return
    try:
        from app.events.schemas import CopilotEventType

        await kafka_producer.publish(
            CopilotEventType.rag_cache_invalidate,
            tenant_id,
            {
                "document_id": document_id,
                "collection": collection,
            },
        )
    except Exception as exc:
        logger.warning("cache_invalidation_kafka_failed", error=str(exc))
