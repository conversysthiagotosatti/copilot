"""Governed Qdrant logical collections and authority model."""

from __future__ import annotations

from typing import Any, TypedDict

GOVERNANCE_VERSION = 1


class CollectionSpec(TypedDict):
    type: str
    priority: float
    allow_grounding: bool


GOVERNED_COLLECTIONS: dict[str, CollectionSpec] = {
    "official_docs": {
        "type": "knowledge",
        "priority": 1.0,
        "allow_grounding": True,
    },
    "enterprise_docs": {
        "type": "knowledge",
        "priority": 0.95,
        "allow_grounding": True,
    },
    "architecture_guides": {
        "type": "knowledge",
        "priority": 0.95,
        "allow_grounding": True,
    },
    "product_catalog": {
        "type": "catalog",
        "priority": 0.8,
        "allow_grounding": True,
    },
    "conversation_memory": {
        "type": "memory",
        "priority": 0.2,
        "allow_grounding": False,
    },
    "chat_history": {
        "type": "memory",
        "priority": 0.1,
        "allow_grounding": False,
    },
    "generated_responses": {
        "type": "generated",
        "priority": 0.0,
        "allow_grounding": False,
    },
}

GROUNDING_ONLY_COLLECTIONS: tuple[str, ...] = ("official_docs", "enterprise_docs")

NON_GROUNDING_COLLECTIONS: tuple[str, ...] = (
    "conversation_memory",
    "chat_history",
    "generated_responses",
)

# Legacy ingest suffixes (pre-governance) mapped to logical collections for search fallback.
LEGACY_SUFFIX_TO_LOGICAL: dict[str, str] = {
    "cloud_templates": "enterprise_docs",
    "cloud_runbooks": "official_docs",
    "cloud_security": "official_docs",
    "terraform_modules": "architecture_guides",
    "vmware_docs": "architecture_guides",
    "proxmox_docs": "architecture_guides",
    "kubernetes_docs": "architecture_guides",
    "greenlake_docs": "enterprise_docs",
    "finops_docs": "enterprise_docs",
    "system_json": "enterprise_docs",
    "ctx-both": "enterprise_docs",
    "ctx-cloud": "enterprise_docs",
    "ctx-marketplace": "product_catalog",
    "docs-both": "enterprise_docs",
    "docs-cloud": "enterprise_docs",
    "docs-marketplace": "product_catalog",
}

BLOCKED_INGEST_DOCUMENT_TYPES: frozenset[str] = frozenset(
    {
        "assistant",
        "chat",
        "chat_history",
        "conversation",
        "conversation_memory",
        "generated",
        "generated_responses",
        "llm_output",
        "memory",
        "user_message",
    }
)

BLOCKED_INGEST_SOURCE_TYPES: frozenset[str] = frozenset(
    {
        "assistant",
        "chat_history",
        "conversation_memory",
        "generated_responses",
        "memory",
        "generated",
    }
)


def collection_priority(logical: str) -> float:
    spec = GOVERNED_COLLECTIONS.get(logical)
    return float(spec["priority"]) if spec else 0.5


def collection_allows_grounding(logical: str) -> bool:
    spec = GOVERNED_COLLECTIONS.get(logical)
    return bool(spec["allow_grounding"]) if spec else True


def is_non_grounding_logical(logical: str | None) -> bool:
    return logical in NON_GROUNDING_COLLECTIONS if logical else False
