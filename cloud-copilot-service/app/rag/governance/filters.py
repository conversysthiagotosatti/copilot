"""Post-retrieval governance filters."""

from __future__ import annotations

from typing import Any

from app.config.logging import get_logger
from app.rag.governance.policies import RetrievalPolicy
from app.rag.governance.registry import (
    BLOCKED_INGEST_DOCUMENT_TYPES,
    BLOCKED_INGEST_SOURCE_TYPES,
    NON_GROUNDING_COLLECTIONS,
)
from app.schemas.rag import RAGChunk

logger = get_logger(__name__)


def _meta(chunk: RAGChunk) -> dict[str, Any]:
    return chunk.metadata or {}


def is_likely_generated(meta: dict[str, Any]) -> bool:
    if meta.get("generated_by_ai") is True:
        return True
    logical = str(
        meta.get("governance_collection") or meta.get("logical_collection") or ""
    ).lower()
    if logical in NON_GROUNDING_COLLECTIONS:
        return True
    for key in ("document_type", "source_type", "knowledge_type", "source"):
        val = str(meta.get(key) or "").lower()
        if val in BLOCKED_INGEST_DOCUMENT_TYPES or val in BLOCKED_INGEST_SOURCE_TYPES:
            return True
        if val in ("assistant", "generated", "chat_history", "conversation_memory"):
            return True
    if str(meta.get("ingest_source") or "").lower() in ("assistant", "llm_output", "chat"):
        return True
    return False


def chunk_allows_grounding(meta: dict[str, Any]) -> bool:
    if is_likely_generated(meta):
        return False
    if meta.get("allow_grounding") is False:
        return False
    logical = str(
        meta.get("governance_collection") or meta.get("logical_collection") or ""
    ).lower()
    if logical in NON_GROUNDING_COLLECTIONS:
        return False
    if meta.get("allow_grounding") is True:
        return True
    if int(meta.get("governance_version") or 0) >= 1:
        return bool(meta.get("allow_grounding"))
    # Legacy chunks without governance tags: allow only if not blocked heuristics
    return not is_likely_generated(meta)


def filter_generated_content(chunks: list[RAGChunk]) -> list[RAGChunk]:
    out = [c for c in chunks if not is_likely_generated(_meta(c))]
    removed = len(chunks) - len(out)
    if removed:
        logger.info("governance_filtered_generated", removed=removed)
    return out


def filter_grounding_capable(
    chunks: list[RAGChunk],
    *,
    require_grounding: bool,
) -> list[RAGChunk]:
    if not require_grounding:
        return chunks
    out = [c for c in chunks if chunk_allows_grounding(_meta(c))]
    removed = len(chunks) - len(out)
    if removed:
        logger.info("governance_filtered_non_grounding", removed=removed)
    return out


def filter_low_authority(
    chunks: list[RAGChunk],
    *,
    min_authority_score: float,
) -> list[RAGChunk]:
    return _filter_low_authority_simple(chunks, min_authority_score=min_authority_score)


def _filter_low_authority_simple(
    chunks: list[RAGChunk],
    *,
    min_authority_score: float,
) -> list[RAGChunk]:
    out: list[RAGChunk] = []
    for c in chunks:
        meta = _meta(c)
        if is_likely_generated(meta):
            continue
        auth = float(meta.get("authority_score", -1.0))
        if auth < 0:
            if c.score >= min_authority_score:
                out.append(c)
            continue
        if auth >= min_authority_score:
            out.append(c)
    return out


def apply_policy_filters(
    chunks: list[RAGChunk],
    policy: RetrievalPolicy,
) -> list[RAGChunk]:
    if not policy.get("allow_generated_content", False):
        chunks = filter_generated_content(chunks)
    if policy.get("require_grounding"):
        chunks = filter_grounding_capable(chunks, require_grounding=True)
    min_auth = float(policy.get("min_authority_score") or 0.0)
    if min_auth > 0:
        chunks = _filter_low_authority_simple(chunks, min_authority_score=min_auth)
    return chunks
