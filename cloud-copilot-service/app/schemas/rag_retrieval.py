"""RAG retrieval outcome including cache metadata for chat assembly."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.cache.retrieval.lookup import CacheLookupResult
from app.schemas.rag import RAGChunk


@dataclass
class RagRetrievalOutcome:
    chunks: list[RAGChunk]
    lookup: CacheLookupResult = field(default_factory=CacheLookupResult)

    @property
    def cache_hit(self) -> bool:
        return self.lookup.hit

    @property
    def compressed_context(self) -> str | None:
        return self.lookup.compressed_context
