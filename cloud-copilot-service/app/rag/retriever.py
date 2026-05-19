"""Retrieval: LangChain + OpenAI text-embedding-3-large + Qdrant (ou stub local)."""

from __future__ import annotations

import time
from typing import Any, Literal
from uuid import UUID

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.embeddings import openai_rag_configured, qdrant_rag_configured
from app.schemas.rag import RAGChunk
from app.schemas.rag_retrieval import RagRetrievalOutcome
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)

VectorBackend = Literal["openai_qdrant", "stub"]


class RagRetriever:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._langchain: Any = None

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def vector_backend(self, openai_api_key: str | None = None) -> VectorBackend:
        forced = (self.settings.rag_vector_backend or "auto").lower()
        if forced == "stub":
            return "stub"
        ready = openai_rag_configured(openai_api_key) and qdrant_rag_configured()
        if forced in ("openai", "openai_qdrant", "qdrant"):
            return "openai_qdrant" if ready else "stub"
        if ready:
            return "openai_qdrant"
        return "stub"

    def _langchain_service(self):
        if self._langchain is None:
            from app.rag.langchain_rag import LangchainOpenAIRAG

            self._langchain = LangchainOpenAIRAG(settings=self.settings)
        return self._langchain

    async def ingest(
        self,
        tenant_id: UUID,
        document_id: str,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
        collection: str | None = None,
        chunk_strategy: str = "context",
        max_chunk_chars: int = 1200,
        chunk_overlap: int = 150,
        openai_api_key: str | None = None,
    ) -> dict[str, Any]:
        if self.vector_backend(openai_api_key) != "openai_qdrant":
            raise ValueError(
                "Ingest com vetorizacao requer OPENAI_API_KEY (ou openai_api_key no body), "
                "QDRANT_PATH ou QDRANT_URL e RAG_EMBEDDING_MODEL=text-embedding-3-large."
            )
        return await self._langchain_service().ingest(
            tenant_id,
            document_id,
            text,
            metadata=metadata or {},
            collection=collection,
            chunk_strategy=chunk_strategy,
            max_chunk_chars=max_chunk_chars,
            chunk_overlap=chunk_overlap,
            openai_api_key=openai_api_key,
        )

    async def purge(
        self,
        tenant_id: UUID,
        document_id: str,
        *,
        collection: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self.vector_backend() != "openai_qdrant":
            return {"skipped": True, "reason": "stub_backend"}
        return await self._langchain_service().purge(
            tenant_id,
            document_id,
            collection=collection,
            metadata=metadata,
        )

    async def retrieve(
        self,
        tenant_id: UUID,
        query: str,
        *,
        top_k: int = 8,
        collection: str | None = None,
        context_hints: str | None = None,
        multi_query: bool = True,
        openai_api_key: str | None = None,
        metadata_filters: dict[str, Any] | None = None,
    ) -> RagRetrievalOutcome:
        start = time.perf_counter()
        try:
            if self.vector_backend(openai_api_key) == "openai_qdrant":
                outcome = await self._langchain_service().retrieve(
                    tenant_id,
                    query,
                    top_k=top_k,
                    collection=collection,
                    context_hints=context_hints,
                    multi_query=multi_query,
                    openai_api_key=openai_api_key,
                    metadata_filters=metadata_filters,
                )
                if isinstance(outcome, RagRetrievalOutcome):
                    return outcome
                return RagRetrievalOutcome(chunks=outcome)
            logger.warning("rag_stub_backend_no_vectors")
            return RagRetrievalOutcome(chunks=[])
        finally:
            metrics_registry.rag_query_latency.observe(time.perf_counter() - start)
