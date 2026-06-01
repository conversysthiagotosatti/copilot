"""Block indexing of AI outputs, chat history, and non-authoritative content."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.config.logging import get_logger
from app.rag.governance.metadata import enrich_governance_metadata, resolve_logical_collection
from app.rag.governance.registry import (
    BLOCKED_INGEST_DOCUMENT_TYPES,
    BLOCKED_INGEST_SOURCE_TYPES,
    NON_GROUNDING_COLLECTIONS,
)

logger = get_logger(__name__)


class IngestGovernanceError(ValueError):
    """Raised when ingest violates chunk governance rules."""


def _is_blocked_type(value: str) -> bool:
    v = (value or "").strip().lower()
    return v in BLOCKED_INGEST_DOCUMENT_TYPES or v in BLOCKED_INGEST_SOURCE_TYPES


def validate_ingest_allowed(metadata: dict[str, Any] | None) -> None:
    meta = metadata or {}
    if meta.get("generated_by_ai") is True:
        raise IngestGovernanceError(
            "Cannot index AI-generated content (generated_by_ai=true). "
            "Use conversation_memory without grounding."
        )
    for key in ("document_type", "source_type", "source", "knowledge_type"):
        raw = meta.get(key)
        if raw and _is_blocked_type(str(raw)):
            raise IngestGovernanceError(
                f"Blocked ingest document classification: {key}={raw}"
            )
    logical = resolve_logical_collection(meta)
    if logical in NON_GROUNDING_COLLECTIONS:
        raise IngestGovernanceError(
            f"Collection '{logical}' is not allowed for knowledge ingest. "
            "Use official_docs or enterprise_docs."
        )
    text_marker = str(meta.get("ingest_source") or meta.get("source") or "")
    if text_marker.lower() in ("assistant", "chat", "llm_output"):
        raise IngestGovernanceError(f"Blocked ingest source marker: {text_marker}")


def prepare_ingest_metadata(
    tenant_id: UUID,
    metadata: dict[str, Any] | None,
    collection_hint: str | None = None,
) -> tuple[dict[str, Any], str]:
    """
    Validate ingest, enrich metadata, return (metadata, logical_collection_suffix).
    """
    validate_ingest_allowed(metadata)
    logical = resolve_logical_collection(metadata, collection_hint)
    enriched = enrich_governance_metadata(
        metadata,
        tenant_id=tenant_id,
        collection_hint=logical,
        generated_by_ai=False,
    )
    return enriched, logical
