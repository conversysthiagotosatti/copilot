"""Performance cache keys — tenant + normalized query + intent + response_type."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from app.runtime_performance.query_normalize import normalize_for_retrieval


def build_performance_cache_fingerprint(
    tenant_id: UUID,
    query: str,
    *,
    metadata: dict[str, Any] | None = None,
    retrieve_k: int = 0,
    llm_k: int = 0,
) -> str:
    meta = metadata or {}
    norm = normalize_for_retrieval(query)
    parts = [
        str(tenant_id),
        norm,
        str(meta.get("response_type", "")),
        str(meta.get("pipeline_mode", "")),
        str(meta.get("governance_intent", "")),
        str(retrieve_k),
        str(llm_k),
    ]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
