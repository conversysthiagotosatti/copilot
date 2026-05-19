"""Qdrant collection tuning: HNSW, payload indexes, optional quantization."""

from __future__ import annotations

from app.config.logging import get_logger
from app.config.settings import Settings
from app.rag.embeddings import embedding_vector_size
from app.rag.qdrant_client import build_qdrant_client
from qdrant_client.http import models as qm

logger = get_logger(__name__)

PAYLOAD_INDEX_FIELDS = (
    "tenant_id",
    "module",
    "provider",
    "environment",
    "document_type",
    "document_id",
    "collection",
    "tags",
)


def ensure_collection_optimized(coll_name: str, settings: Settings) -> None:
    """Create or update collection with enterprise retrieval defaults."""
    client = build_qdrant_client(settings)
    dim = embedding_vector_size(settings)

    hnsw = qm.HnswConfigDiff(
        m=settings.rag_qdrant_hnsw_m,
        ef_construct=settings.rag_qdrant_ef_construct,
        full_scan_threshold=settings.rag_qdrant_full_scan_threshold,
    )

    try:
        info = client.get_collection(coll_name)
        # Ensure payload indexes on existing collections
        _ensure_payload_indexes(client, coll_name)
        if settings.rag_qdrant_optimize_on_access:
            try:
                client.update_collection(
                    collection_name=coll_name,
                    hnsw_config=hnsw,
                )
            except Exception as exc:
                logger.debug("qdrant_hnsw_update_skipped", collection=coll_name, error=str(exc))
        return
    except Exception:
        pass

    logger.info("qdrant_create_optimized_collection", collection=coll_name)
    vectors_config: qm.VectorParams | dict = qm.VectorParams(
        size=dim,
        distance=qm.Distance.COSINE,
        on_disk=settings.rag_qdrant_vectors_on_disk,
    )

    quant = None
    if settings.rag_qdrant_quantization_enabled:
        quant = qm.ScalarQuantization(
            scalar=qm.ScalarQuantizationConfig(
                type=qm.ScalarType.INT8,
                quantile=0.99,
                always_ram=True,
            )
        )

    client.create_collection(
        collection_name=coll_name,
        vectors_config=vectors_config,
        hnsw_config=hnsw,
        quantization_config=quant,
        on_disk_payload=settings.rag_qdrant_payload_on_disk,
    )
    _ensure_payload_indexes(client, coll_name)


def _ensure_payload_indexes(client, coll_name: str) -> None:
    for field in PAYLOAD_INDEX_FIELDS:
        try:
            client.create_payload_index(
                collection_name=coll_name,
                field_name=field,
                field_schema=qm.PayloadSchemaType.KEYWORD,
            )
        except Exception:
            pass
