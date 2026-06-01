"""Index premium chunks into Qdrant via LangChain vector store."""

from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from langchain_core.documents import Document

from app.config.settings import Settings
from app.rag.embeddings import embedding_vector_size
from app.rag.models.chunk import ChunkLevel, PremiumChunk, PremiumIngestionResult
from app.rag.qdrant_optimize import ensure_collection_optimized


def _chunk_to_document(
    chunk: PremiumChunk,
    *,
    tenant_id: UUID,
    collection: str | None,
    base_metadata: dict[str, Any],
) -> Document:
    meta = chunk.to_payload(tenant_id=str(tenant_id), collection=collection)
    for key in ("module", "provider", "environment", "document_type", "tags"):
        if key in base_metadata and base_metadata[key] is not None:
            meta[key] = base_metadata[key]
    meta["document_id"] = chunk.document_id
    meta["chunk_id"] = chunk.chunk_id
    text = chunk.contextualized_content or chunk.content
    return Document(page_content=text, metadata=meta)


def index_premium_chunks(
    result: PremiumIngestionResult,
    *,
    tenant_id: UUID,
    collection_name: str,
    settings: Settings,
    base_metadata: dict[str, Any],
    collection: str | None,
    openai_api_key: str | None = None,
    index_parents: bool = True,
) -> dict[str, Any]:
    from app.rag.langchain_rag import _get_vectorstore

    ensure_collection_optimized(collection_name, settings)
    store = _get_vectorstore(collection_name, settings, openai_api_key=openai_api_key)

    to_index: list[PremiumChunk] = list(result.children)
    if index_parents:
        to_index = list(result.parents) + to_index

    if not to_index:
        return {
            "chunks": 0,
            "children": 0,
            "parents": 0,
        }

    docs = [
        _chunk_to_document(c, tenant_id=tenant_id, collection=collection, base_metadata=base_metadata)
        for c in to_index
    ]
    ids = [
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"{tenant_id}:{c.document_id}:{c.chunk_id}"))
        for c in to_index
    ]
    store.add_documents(documents=docs, ids=ids)

    child_count = sum(1 for c in to_index if c.level == ChunkLevel.CHILD)
    parent_count = sum(1 for c in to_index if c.level == ChunkLevel.PARENT)

    return {
        "chunks": len(to_index),
        "children": child_count,
        "parents": parent_count,
        "chunk_preview": result.chunk_preview,
        "ingestion_metrics": result.metrics,
        "embedding_model": settings.rag_embedding_model,
        "embedding_dimensions": embedding_vector_size(settings),
        "chunk_strategy": "premium_semantic",
    }
