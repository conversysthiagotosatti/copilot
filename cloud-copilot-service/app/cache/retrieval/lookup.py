"""Cache lookup result for retrieval reuse telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.schemas.rag import RAGChunk

CacheHitType = Literal["exact", "semantic", "miss"]


@dataclass
class CacheLookupResult:
    chunks: list[RAGChunk] | None = None
    hit_type: CacheHitType = "miss"
    similarity_score: float = 0.0
    reuse_tier: str = "none"
    compressed_context: str | None = None
    cache_layer: str = "miss"
    intent_cluster: str | None = None

    @property
    def hit(self) -> bool:
        return self.hit_type != "miss" and self.chunks is not None
