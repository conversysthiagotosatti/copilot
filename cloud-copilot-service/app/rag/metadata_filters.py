"""Mandatory tenant-scoped metadata filters for Qdrant (no cross-tenant retrieval)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from qdrant_client.http import models as qm

from app.config.logging import get_logger

logger = get_logger(__name__)

FILTER_KEYS = ("tenant_id", "module", "provider", "environment", "document_type", "tags")


def normalize_retrieval_metadata(
    tenant_id: UUID,
    metadata: dict[str, Any] | None,
) -> dict[str, str]:
    """Build canonical filter payload; tenant_id is always enforced."""
    out: dict[str, str] = {"tenant_id": str(tenant_id)}
    if not metadata:
        return out
    for key in FILTER_KEYS:
        if key == "tenant_id":
            continue
        raw = metadata.get(key)
        if raw is None:
            continue
        if key == "tags":
            if isinstance(raw, (list, tuple)):
                for i, tag in enumerate(raw[:8]):
                    if tag:
                        out[f"tag_{i}"] = str(tag).strip()[:128]
            elif raw:
                out["tags"] = str(raw).strip()[:256]
            continue
        val = str(raw).strip()
        if val:
            out[key] = val[:256]
    # Reject cross-tenant override attempts
    if metadata.get("tenant_id") and str(metadata["tenant_id"]) != str(tenant_id):
        logger.warning("rag_cross_tenant_filter_blocked", requested=str(metadata.get("tenant_id")))
    return out


def _payload_key(field: str) -> str:
    """LangChain QdrantVectorStore persiste Document em payload.metadata.*"""
    return f"metadata.{field}"


def build_qdrant_filter(
    tenant_id: UUID,
    metadata: dict[str, Any] | None = None,
) -> qm.Filter:
    """Qdrant filter: tenant_id MUST match; optional module/provider/environment/document_type."""
    normalized = normalize_retrieval_metadata(tenant_id, metadata)
    must: list[qm.Condition] = [
        qm.FieldCondition(
            key=_payload_key("tenant_id"),
            match=qm.MatchValue(value=normalized["tenant_id"]),
        )
    ]
    for key in ("module", "provider", "environment", "document_type"):
        if key in normalized:
            must.append(
                qm.FieldCondition(
                    key=_payload_key(key),
                    match=qm.MatchValue(value=normalized[key]),
                )
            )
    if "tags" in normalized:
        must.append(
            qm.FieldCondition(
                key=_payload_key("tags"),
                match=qm.MatchValue(value=normalized["tags"]),
            )
        )
    return qm.Filter(must=must)


def filter_cache_suffix(metadata: dict[str, str]) -> str:
    parts = [f"{k}={metadata[k]}" for k in sorted(metadata.keys()) if k != "tenant_id"]
    return "|".join(parts) if parts else "*"
