"""Tenant-safe cache keys and query normalization for retrieval cache."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.config.settings import Settings, get_settings
from app.cache.retrieval.fingerprint import normalize_query, normalized_fingerprint
from app.rag.metadata_filters import filter_cache_suffix, normalize_retrieval_metadata


@dataclass(frozen=True)
class CacheScope:
    """Multi-tenant cache isolation — never omit tenant_id."""

    tenant_id: str
    module: str = "both"
    provider: str = "openai"
    environment: str = "local"

    def prefix(self) -> str:
        return (
            f"tenant:{self.tenant_id}:"
            f"{_safe(self.module)}:{_safe(self.provider)}:{_safe(self.environment)}"
        )


def _safe(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", (value or "default").lower())[:64]


def semantic_fingerprint(query: str) -> str:
    """Stable hash for exact cache keys."""
    norm = normalize_query(query)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]


def scope_from_metadata(
    tenant_id: UUID,
    metadata: dict[str, Any] | None,
    settings: Settings | None = None,
) -> CacheScope:
    s = settings or get_settings()
    meta = normalize_retrieval_metadata(tenant_id, metadata)
    return CacheScope(
        tenant_id=str(tenant_id),
        module=meta.get("module", "both"),
        provider=meta.get("provider", "openai"),
        environment=meta.get("environment", s.environment),
    )


def exact_context_key(
    scope: CacheScope,
    *,
    query: str,
    collection: str | None,
    filter_suffix: str,
    retrieve_k: int,
    llm_k: int,
) -> str:
    coll = (collection or "*").lower()
    fp = semantic_fingerprint(query)
    return (
        f"{scope.prefix()}:ctx:{coll}:{filter_suffix}:{retrieve_k}:{llm_k}:{fp}"
    )


def normalized_context_key(
    scope: CacheScope,
    *,
    collection: str | None,
    filter_suffix: str,
    retrieve_k: int,
    llm_k: int,
    query: str,
) -> str:
    """Layer 2 — stopword-stripped semantic signature."""
    coll = (collection or "*").lower()
    sig = normalized_fingerprint(query)
    return f"{scope.prefix()}:normctx:{coll}:{filter_suffix}:{retrieve_k}:{llm_k}:{sig}"


def intent_cluster_context_key(
    scope: CacheScope,
    *,
    cluster_id: str,
    collection: str | None,
    filter_suffix: str,
    retrieve_k: int,
    llm_k: int,
) -> str:
    from app.cache.retrieval.intent_clustering import cluster_cache_suffix

    coll = (collection or "*").lower()
    return (
        f"{scope.prefix()}:icl:{cluster_cache_suffix(cluster_id)}:"
        f"{coll}:{filter_suffix}:{retrieve_k}:{llm_k}"
    )


def semantic_index_key(scope: CacheScope) -> str:
    return f"{scope.prefix()}:sem:index"


def embedding_cache_key(scope: CacheScope, model: str, text: str) -> str:
    fp = semantic_fingerprint(text)
    return f"{scope.prefix()}:emb:{_safe(model)}:{fp}"


def tenant_config_key(scope: CacheScope) -> str:
    return f"{scope.prefix()}:config"


def invalidation_pattern(scope: CacheScope) -> str:
    """Redis SCAN pattern for tenant scope invalidation."""
    return f"{scope.prefix()}:*"
