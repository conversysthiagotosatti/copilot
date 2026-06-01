"""Enterprise regeneration — wraps governance strict retrieval + metrics."""

from __future__ import annotations

from uuid import UUID

from app.config.settings import Settings, get_settings
from app.enterprise_optimization.metrics import record_regeneration_event
from app.rag.governance.regeneration import regeneration_retrieve
from app.schemas.rag import RAGChunk


def enterprise_regeneration_retrieve(
    tenant_id: UUID,
    query: str,
    *,
    metadata_filters: dict | None = None,
    context_hints: str | None = None,
    openai_api_key: str | None = None,
    settings: Settings | None = None,
) -> list[RAGChunk]:
    """
    Regeneration pipeline:
    1. Boost top-k (via rag_regeneration_boost in pipeline)
    2. Official/enterprise collections only (governance)
    3. Re-rank + compress on return path through retrieve_via_pipeline
    """
    s = settings or get_settings()
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return regeneration_retrieve(
            tenant_id,
            query,
            metadata_filters=metadata_filters,
            context_hints=context_hints,
            openai_api_key=openai_api_key,
            settings=s,
        )

    meta = dict(metadata_filters or {})
    meta["rag_grounding_only"] = True
    meta["rag_regeneration_boost"] = True
    meta["governance_intent"] = "architecture"

    record_regeneration_event("enterprise_pipeline")
    chunks = regeneration_retrieve(
        tenant_id,
        query,
        metadata_filters=meta,
        context_hints=context_hints,
        openai_api_key=openai_api_key,
        settings=s,
    )
    return chunks
