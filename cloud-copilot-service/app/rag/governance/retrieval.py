"""Governed retrieval pipeline — knowledge isolation and authority ranking."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.governance.authority_rerank import rerank_chunks
from app.rag.governance.filters import apply_policy_filters, filter_generated_content
from app.rag.governance.grounding_mode import evaluate_grounding_only_mode
from app.rag.governance.observability import record_retrieval_governance
from app.rag.governance.policies import (
    classify_retrieval_intent,
    get_retrieval_policy,
    select_collections,
    select_grounding_only_collections,
)
from app.schemas.rag import RAGChunk

logger = get_logger(__name__)


def apply_governance_to_chunks(
    chunks: list[RAGChunk],
    *,
    query: str,
    intent: str | None = None,
    metadata: dict[str, Any] | None = None,
    settings: Settings | None = None,
    grounding_only: bool = False,
    llm_k: int | None = None,
) -> tuple[list[RAGChunk], dict[str, Any]]:
    """Post-retrieval governance: filter, rerank, observe."""
    s = settings or get_settings()
    if not getattr(s, "rag_governance_enabled", True):
        return chunks, {}

    meta = metadata or {}
    gov_intent = intent or classify_retrieval_intent(
        query, metadata_intent=str(meta.get("governance_intent") or "")
    )
    if grounding_only or meta.get("rag_grounding_only"):
        gov_intent = "architecture"
        grounding_only = True

    before = len(chunks)
    policy = get_retrieval_policy("architecture" if grounding_only else gov_intent)
    if grounding_only:
        policy = {
            **policy,
            "allow_generated_content": False,
            "require_grounding": True,
            "min_authority_score": max(float(policy.get("min_authority_score", 0.7)), 0.75),
        }

    filtered_gen = 0
    if not policy.get("allow_generated_content", False):
        after_gen = filter_generated_content(chunks)
        filtered_gen = len(chunks) - len(after_gen)
        chunks = after_gen

    chunks = apply_policy_filters(chunks, policy)
    chunks = rerank_chunks(chunks, query, top_k=llm_k)

    stats = record_retrieval_governance(
        chunks,
        intent=gov_intent,
        filtered_generated=filtered_gen,
    )
    stats["governance_intent"] = gov_intent
    stats["grounding_only"] = grounding_only
    stats["chunks_before"] = before
    stats["chunks_after"] = len(chunks)
    stats["filtered_generated"] = filtered_gen

    log_extra = {
        k: round(v, 3) if isinstance(v, float) else v for k, v in stats.items()
    }
    logger.info(
        "rag_governance_applied",
        intent=gov_intent,
        before=before,
        after=len(chunks),
        **log_extra,
    )
    return chunks, stats


def resolve_governed_collection_names(
    tenant_id: UUID,
    *,
    query: str,
    settings: Settings | None = None,
    metadata: dict[str, Any] | None = None,
    collection_hint: str | None = None,
    grounding_only: bool = False,
) -> list[str]:
    """Physical Qdrant collection names for governed retrieval."""
    from app.rag.collection_resolver import qdrant_collection_name
    from app.rag.governance.registry import LEGACY_SUFFIX_TO_LOGICAL
    from app.rag.qdrant_search import collection_exists

    s = settings or get_settings()
    meta = metadata or {}
    gov_intent = classify_retrieval_intent(
        query, metadata_intent=str(meta.get("governance_intent") or "")
    )

    if grounding_only or meta.get("rag_grounding_only"):
        logical = select_grounding_only_collections()
    elif collection_hint and collection_hint in select_collections(gov_intent):
        logical = [collection_hint]
    else:
        logical = select_collections(gov_intent)

    physical: list[str] = []
    for log in logical:
        name = qdrant_collection_name(tenant_id, log, s)
        if collection_exists(name, s):
            physical.append(name)

    if not physical:
        for legacy_suffix, log in LEGACY_SUFFIX_TO_LOGICAL.items():
            if log not in logical:
                continue
            name = qdrant_collection_name(tenant_id, legacy_suffix, s)
            if collection_exists(name, s) and name not in physical:
                physical.append(name)
        base = qdrant_collection_name(tenant_id, None, s)
        if collection_exists(base, s) and base not in physical:
            physical.append(base)

    return physical
