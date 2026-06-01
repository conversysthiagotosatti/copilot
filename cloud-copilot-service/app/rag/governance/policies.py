"""Retrieval policies and collection selection by intent."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from app.rag.governance.registry import (
    GOVERNED_COLLECTIONS,
    GROUNDING_ONLY_COLLECTIONS,
)

_ARCHITECTURE_INTENTS: frozenset[str] = frozenset(
    {
        "architecture",
        "sizing",
        "infrastructure",
        "security",
        "postgresql",
        "observability",
        "siem",
        "kubernetes",
        "vmware",
    }
)

_ARCH_KEYWORDS = re.compile(
    r"\b("
    r"architecture|arquitetura|sizing|dimensionamento|infrastructure|infraestrutura|"
    r"security|segurança|seguranca|postgresql|postgres|observability|observabilidade|"
    r"siem|kubernetes|k8s|vmware|vsphere|terraform|runbook|ha\s|high\s+availability|"
    r"finops|greenlake|proxmox|helm"
    r")\b",
    re.I,
)


class RetrievalPolicy(TypedDict, total=False):
    allow_generated_content: bool
    min_authority_score: float
    require_grounding: bool
    prefer_official_docs: bool


RETRIEVAL_POLICIES: dict[str, RetrievalPolicy] = {
    "architecture": {
        "allow_generated_content": False,
        "min_authority_score": 0.7,
        "require_grounding": True,
        "prefer_official_docs": True,
    },
    "general": {
        "allow_generated_content": False,
        "min_authority_score": 0.55,
        "require_grounding": True,
        "prefer_official_docs": False,
    },
    "chat": {
        "allow_generated_content": True,
        "require_grounding": False,
    },
}


def classify_retrieval_intent(query: str, *, metadata_intent: str | None = None) -> str:
    """Map user query to governance retrieval intent."""
    if metadata_intent:
        mi = metadata_intent.strip().lower()
        if mi in RETRIEVAL_POLICIES:
            return mi
        if mi in _ARCHITECTURE_INTENTS:
            return "architecture"
    q = (query or "").strip()
    if _ARCH_KEYWORDS.search(q):
        return "architecture"
    return "general"


def select_collections(intent: str) -> list[str]:
    """Select logical Qdrant collection suffixes for retrieval."""
    if intent in _ARCHITECTURE_INTENTS or intent == "architecture":
        return [
            "official_docs",
            "enterprise_docs",
            "architecture_guides",
            "product_catalog",
        ]
    if intent == "chat":
        return list(GOVERNED_COLLECTIONS.keys())
    return ["official_docs", "enterprise_docs"]


def select_grounding_only_collections() -> list[str]:
    return list(GROUNDING_ONLY_COLLECTIONS)


def get_retrieval_policy(intent: str) -> RetrievalPolicy:
    if intent in RETRIEVAL_POLICIES:
        return RETRIEVAL_POLICIES[intent]
    if intent in _ARCHITECTURE_INTENTS:
        return RETRIEVAL_POLICIES["architecture"]
    return RETRIEVAL_POLICIES["general"]


def policy_as_dict(intent: str) -> dict[str, Any]:
    return dict(get_retrieval_policy(intent))
