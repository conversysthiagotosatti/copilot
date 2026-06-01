"""Mandatory governance metadata for RAG chunks."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.rag.governance.registry import (
    GOVERNED_COLLECTIONS,
    GOVERNANCE_VERSION,
    LEGACY_SUFFIX_TO_LOGICAL,
    collection_allows_grounding,
    collection_priority,
)

# document_type / source hints -> logical collection for ingest routing
_DOCUMENT_TYPE_TO_LOGICAL: dict[str, str] = {
    "file": "enterprise_docs",
    "text": "enterprise_docs",
    "system_json": "enterprise_docs",
    "official_doc": "official_docs",
    "official_docs": "official_docs",
    "runbook": "official_docs",
    "cloud_runbooks": "official_docs",
    "cloud_security": "official_docs",
    "cloud_templates": "enterprise_docs",
    "terraform_modules": "architecture_guides",
    "vmware_docs": "architecture_guides",
    "proxmox_docs": "architecture_guides",
    "kubernetes_docs": "architecture_guides",
    "greenlake_docs": "enterprise_docs",
    "finops_docs": "enterprise_docs",
    "architecture": "architecture_guides",
    "architecture_guide": "architecture_guides",
    "sizing_guide": "architecture_guides",
    "product": "product_catalog",
    "product_catalog": "product_catalog",
    "catalog": "product_catalog",
}

_KNOWLEDGE_TYPE_BY_LOGICAL: dict[str, str] = {
    "official_docs": "official_documentation",
    "enterprise_docs": "enterprise_knowledge",
    "architecture_guides": "enterprise_architecture",
    "product_catalog": "product_catalog",
    "conversation_memory": "conversation_memory",
    "chat_history": "chat_history",
    "generated_responses": "generated_response",
}


def resolve_logical_collection(
    metadata: dict[str, Any] | None,
    collection_hint: str | None = None,
) -> str:
    if collection_hint and collection_hint.strip() in GOVERNED_COLLECTIONS:
        return collection_hint.strip()
    meta = metadata or {}
    for key in ("governance_collection", "logical_collection", "rag_collection"):
        raw = meta.get(key)
        if raw and str(raw).strip() in GOVERNED_COLLECTIONS:
            return str(raw).strip()
    coll = str(meta.get("collection") or "").strip()
    if coll in GOVERNED_COLLECTIONS:
        return coll
    dt = str(meta.get("document_type") or meta.get("source_type") or "").strip().lower()
    if dt in _DOCUMENT_TYPE_TO_LOGICAL:
        return _DOCUMENT_TYPE_TO_LOGICAL[dt]
    if dt in LEGACY_SUFFIX_TO_LOGICAL:
        return LEGACY_SUFFIX_TO_LOGICAL[dt]
    src = str(meta.get("source") or "").strip().lower()
    if src == "system_json":
        return "enterprise_docs"
    return "enterprise_docs"


def _authority_for_logical(logical: str, document_type: str) -> float:
    base = collection_priority(logical)
    dt = document_type.lower()
    if dt in ("official_doc", "official_docs", "runbook", "cloud_runbooks", "cloud_security"):
        return min(1.0, max(base, 0.95))
    if dt in ("architecture", "architecture_guide", "sizing_guide", "terraform_modules"):
        return min(1.0, max(base, 0.9))
    if dt in ("system_json",):
        return min(1.0, max(base, 0.88))
    if dt in ("product", "product_catalog", "catalog"):
        return min(1.0, max(base, 0.8))
    return base


def _technical_depth(document_type: str, logical: str) -> float:
    dt = document_type.lower()
    if dt in (
        "terraform_modules",
        "kubernetes_docs",
        "vmware_docs",
        "cloud_security",
        "architecture_guide",
        "sizing_guide",
    ):
        return 0.95
    if logical == "architecture_guides":
        return 0.9
    if logical == "official_docs":
        return 0.85
    if dt == "system_json":
        return 0.65
    return 0.7


def enrich_governance_metadata(
    metadata: dict[str, Any] | None,
    *,
    tenant_id: UUID,
    collection_hint: str | None = None,
    generated_by_ai: bool = False,
) -> dict[str, Any]:
    """Attach mandatory governance fields to ingest metadata."""
    meta = dict(metadata or {})
    logical = resolve_logical_collection(meta, collection_hint)
    document_type = str(meta.get("document_type") or meta.get("source_type") or "technical_reference")
    allow = collection_allows_grounding(logical) and not generated_by_ai
    authority = _authority_for_logical(logical, document_type)
    if generated_by_ai:
        allow = False
        authority = 0.0
        logical = "generated_responses"

    meta.update(
        {
            "governance_version": GOVERNANCE_VERSION,
            "governance_collection": logical,
            "logical_collection": logical,
            "source_type": str(meta.get("source_type") or document_type)[:64],
            "knowledge_type": str(
                meta.get("knowledge_type") or _KNOWLEDGE_TYPE_BY_LOGICAL.get(logical, "enterprise_knowledge")
            )[:64],
            "allow_grounding": allow,
            "authority_score": float(meta.get("authority_score", authority)),
            "generated_by_ai": bool(meta.get("generated_by_ai", generated_by_ai)),
            "tenant_id": str(tenant_id),
            "module": str(meta.get("module") or "cloud")[:32],
            "document_type": document_type[:64],
            "semantic_weight": float(meta.get("semantic_weight", collection_priority(logical))),
            "technical_depth": float(
                meta.get("technical_depth", _technical_depth(document_type, logical))
            ),
            "document_quality": float(meta.get("document_quality", 0.85 if allow else 0.0)),
            "grounding_score": float(meta.get("grounding_score", 1.0 if allow else 0.0)),
        }
    )
    return meta
