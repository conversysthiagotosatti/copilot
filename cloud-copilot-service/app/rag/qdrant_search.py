"""Direct Qdrant search with tenant filters and tuned HNSW params."""

from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from langchain_core.documents import Document
from qdrant_client.http import models as qm

from app.config.logging import get_logger
from app.config.settings import Settings
from app.rag.embedding_cache import embed_query_sync
from app.rag.metadata_filters import build_qdrant_filter
from app.rag.qdrant_client import build_qdrant_client

logger = get_logger(__name__)


def _point_to_doc(point: Any) -> tuple[Document, float]:
    payload = dict(point.payload or {})
    nested = dict(payload.get("metadata") or {})
    text = (
        payload.get("page_content")
        or nested.get("text")
        or payload.get("text")
        or ""
    )
    meta = {**nested, **{k: v for k, v in payload.items() if k not in ("page_content", "metadata", "text")}}
    return Document(page_content=str(text), metadata=meta), float(point.score or 0.0)


def collection_exists(coll_name: str, settings: Settings) -> bool:
    try:
        build_qdrant_client(settings).get_collection(coll_name)
        return True
    except Exception:
        return False


def semantic_search_filtered(
    *,
    collection_name: str,
    tenant_id: UUID,
    query: str,
    limit: int,
    settings: Settings,
    metadata_filters: dict[str, Any] | None = None,
    openai_api_key: str | None = None,
    score_threshold: float | None = None,
) -> list[tuple[Document, float]]:
    if not collection_exists(collection_name, settings):
        return []

    client = build_qdrant_client(settings)
    import time

    from app.telemetry.metrics import metrics_registry

    t_emb = time.perf_counter()
    vector = embed_query_sync(query, settings, api_key=openai_api_key)
    metrics_registry.rag_embedding_latency.observe(time.perf_counter() - t_emb)
    q_filter = build_qdrant_filter(tenant_id, metadata_filters)
    if getattr(settings, "rag_premium_retrieval_enabled", False):
        from app.rag.retrieval.hierarchical import premium_retrieval_filter

        q_filter = premium_retrieval_filter(q_filter, child_only=True)

    threshold = score_threshold if score_threshold is not None else settings.rag_min_score
    search_params = qm.SearchParams(
        hnsw_ef=settings.rag_qdrant_hnsw_ef,
        exact=settings.rag_qdrant_exact_search,
    )

    try:
        response = client.query_points(
            collection_name=collection_name,
            query=vector,
            query_filter=q_filter,
            limit=limit,
            score_threshold=threshold if threshold > 0 else None,
            with_payload=True,
            search_params=search_params,
        )
        hits = response.points
    except Exception as exc:
        logger.warning(
            "qdrant_search_failed",
            collection=collection_name,
            error=str(exc),
        )
        return []

    return [_point_to_doc(p) for p in hits]


def scroll_chunks_by_document(
    *,
    collection_name: str,
    tenant_id: UUID,
    document_id: str,
    settings: Settings,
    limit: int = 64,
) -> list[tuple[Document, float]]:
    """Lista chunks indexados para um document_id (inspecao / admin RAG)."""
    if not collection_exists(collection_name, settings) or not document_id:
        return []

    client = build_qdrant_client(settings)
    base = build_qdrant_filter(tenant_id, None)
    must = list(base.must or [])
    must.append(
        qm.FieldCondition(
            key="metadata.document_id",
            match=qm.MatchValue(value=document_id),
        )
    )
    scroll_filter = qm.Filter(must=must)

    try:
        records, _ = client.scroll(
            collection_name=collection_name,
            scroll_filter=scroll_filter,
            limit=min(limit, 128),
            with_payload=True,
        )
    except Exception as exc:
        logger.warning(
            "qdrant_scroll_failed",
            collection=collection_name,
            document_id=document_id,
            error=str(exc),
        )
        return []

    out: list[tuple[Document, float]] = []
    for point in records:
        doc, score = _point_to_doc(point)
        if doc.page_content.strip():
            out.append((doc, score if score else 1.0))
    out.sort(key=lambda x: int(x[0].metadata.get("chunk_index", 0) or 0))
    return out
