"""Retrieval cache hooks for RAG ingest/purge and optional route wrappers."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.cache.retrieval.invalidation import (
    invalidate_on_document_change,
    publish_cache_invalidation_event,
)


async def on_rag_document_changed(
    tenant_id: UUID,
    document_id: str,
    *,
    collection: str | None = None,
    metadata: dict[str, Any] | None = None,
    kafka_producer: Any | None = None,
) -> None:
    await invalidate_on_document_change(
        tenant_id, document_id, collection=collection, metadata=metadata
    )
    await publish_cache_invalidation_event(
        tenant_id,
        document_id=document_id,
        collection=collection,
        kafka_producer=kafka_producer,
    )
