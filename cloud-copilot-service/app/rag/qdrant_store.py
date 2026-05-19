"""Qdrant vector store facade (async-friendly client usage in routes/services)."""

from typing import Any
from uuid import UUID, uuid4

from qdrant_client import QdrantClient
from qdrant_client.http import models as rest

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.collections import rag_collection_name
from app.rag.embeddings import embedding_vector_size
from app.rag.qdrant_client import build_qdrant_client

logger = get_logger(__name__)


class QdrantVectorStore:
    def __init__(self, settings: Settings | None = None, client: QdrantClient | None = None):
        self._settings = settings
        self._client = client

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def _get_client(self) -> QdrantClient:
        if self._client:
            return self._client
        return build_qdrant_client(self.settings)

    def ensure_collection(self, tenant_id: UUID, vector_size: int | None = None) -> str:
        if vector_size is None:
            vector_size = embedding_vector_size(self.settings)
        name = rag_collection_name(tenant_id, self.settings)
        client = self._get_client()
        try:
            client.get_collection(name)
        except Exception:
            logger.info("qdrant_create_collection", collection=name)
            client.create_collection(
                collection_name=name,
                vectors_config=rest.VectorParams(size=vector_size, distance=rest.Distance.COSINE),
            )
        return name

    def upsert_points(
        self,
        tenant_id: UUID,
        embeddings: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> str:
        if len(embeddings) != len(payloads):
            raise ValueError("embeddings and payloads length mismatch")
        collection = self.ensure_collection(tenant_id, vector_size=len(embeddings[0]))
        points = [
            rest.PointStruct(id=str(uuid4()), vector=vec, payload=payload)
            for vec, payload in zip(embeddings, payloads, strict=True)
        ]
        self._get_client().upsert(collection_name=collection, points=points)
        return collection

    def search(
        self,
        tenant_id: UUID,
        vector: list[float],
        limit: int = 8,
        collection: str | None = None,
    ) -> list[rest.ScoredPoint]:
        coll = collection or self.ensure_collection(tenant_id, vector_size=len(vector))
        return self._get_client().search(
            collection_name=coll,
            query_vector=vector,
            limit=limit,
            with_payload=True,
        )
