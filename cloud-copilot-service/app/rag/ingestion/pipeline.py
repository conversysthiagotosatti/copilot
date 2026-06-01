"""Premium ingestion pipeline: parse → clean → semantic chunk → parent/child → enrich."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.premium_chunking.hierarchical import build_parent_child_chunks
from app.rag.premium_chunking.semantic_engine import SemanticChunkingEngine
from app.rag.embedding_providers import embed_batch_with_retry, resolve_provider
from app.rag.models.chunk import PremiumIngestionResult
from app.rag.parsers.structure import parse_structural_document
from app.rag.processors.cleaning import semantic_clean
from app.rag.processors.metadata_enrichment import enrichment_stats

logger = get_logger(__name__)


class PremiumIngestionPipeline:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def run(
        self,
        text: str,
        *,
        document_id: str,
        document_name: str,
        source_type: str = "text",
        language: str = "pt",
        base_metadata: dict[str, Any] | None = None,
        openai_api_key: str | None = None,
    ) -> PremiumIngestionResult:
        t0 = time.perf_counter()
        cleaned = semantic_clean(text)
        sections = parse_structural_document(cleaned)

        provider = resolve_provider(self.settings, api_key=openai_api_key)
        threshold = float(
            getattr(self.settings, "rag_semantic_chunk_similarity_threshold", 0.82)
        )

        def embed_fn(paragraphs: list[str]) -> list[list[float]]:
            return embed_batch_with_retry(provider, paragraphs, batch_size=24)

        engine = SemanticChunkingEngine(
            similarity_threshold=threshold,
            embed_fn=embed_fn,
        )
        semantic_chunks = engine.chunk_document(sections)

        parents, children = build_parent_child_chunks(
            semantic_chunks,
            document_id=document_id,
            document_name=document_name or document_id,
            source_type=source_type,
            language=language,
            embedding_model=provider.model_name,
            extra_meta=base_metadata,
        )

        elapsed = time.perf_counter() - t0
        metrics = {
            "ingestion_time_ms": int(elapsed * 1000),
            "sections": len(sections),
            "semantic_chunks": len(semantic_chunks),
            "parents": len(parents),
            "children": len(children),
            "paragraphs": engine.metrics.paragraphs,
            "splits_on_similarity": engine.metrics.splits_on_similarity,
            "similarity_threshold": threshold,
            "avg_coherence": engine.metrics.avg_coherence,
            **enrichment_stats(children),
        }

        preview = [
            {
                "chunk_id": c.chunk_id,
                "parent_id": c.parent_id,
                "section": c.section,
                "title": c.title,
                "chars": len(c.content),
                "text_preview": c.content[:240],
                "content_type": c.content_type,
            }
            for c in children[:24]
        ]

        logger.info(
            "premium_ingestion_complete",
            document_id=document_id,
            parents=len(parents),
            children=len(children),
            latency_ms=metrics["ingestion_time_ms"],
        )

        return PremiumIngestionResult(
            parents=parents,
            children=children,
            metrics=metrics,
            chunk_preview=preview,
        )
