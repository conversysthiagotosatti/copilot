"""Strict regeneration retrieval — official docs only, higher top-k."""

from __future__ import annotations

from uuid import UUID

from app.config.settings import Settings, get_settings
from app.rag.governance.policies import select_grounding_only_collections
from app.rag.pipeline.orchestrator import retrieve_via_pipeline
from app.schemas.rag import RAGChunk


def regeneration_retrieve(
    tenant_id: UUID,
    query: str,
    *,
    metadata_filters: dict | None = None,
    context_hints: str | None = None,
    openai_api_key: str | None = None,
    settings: Settings | None = None,
) -> list[RAGChunk]:
    """
    Re-fetch context after Judge failure: official + enterprise only, boosted top-k.
    """
    s = settings or get_settings()
    meta = dict(metadata_filters or {})
    meta["rag_grounding_only"] = True
    meta["governance_intent"] = "architecture"
    meta["rag_regeneration_boost"] = True
    chunks = retrieve_via_pipeline(
        tenant_id,
        query,
        collection=None,
        metadata_filters=meta,
        context_hints=context_hints,
        multi_query=False,
        openai_api_key=openai_api_key,
        settings=s,
    )
    allowed = set(select_grounding_only_collections())
    filtered = [
        c
        for c in chunks
        if str((c.metadata or {}).get("governance_collection", "")) in allowed
        or str((c.metadata or {}).get("logical_collection", "")) in allowed
        or not (c.metadata or {}).get("governance_version")
    ]
    return filtered or chunks
