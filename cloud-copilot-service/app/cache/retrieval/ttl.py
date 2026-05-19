"""Dynamic TTL policies by document / collection context type."""

from __future__ import annotations

from app.config.settings import Settings, get_settings

# seconds
_TTL_BY_DOC_TYPE: dict[str, int] = {
    "cloud_runbooks": 86400,
    "vmware_docs": 86400,
    "proxmox_docs": 86400,
    "kubernetes_docs": 86400,
    "greenlake_docs": 86400,
    "cloud_templates": 43200,
    "terraform_modules": 43200,
    "cloud_security": 43200,
    "finops_docs": 43200,
    "operational": 300,
    "runtime_metrics": 30,
}

_TTL_BY_COLLECTION_HINT: dict[str, int] = {
    "runbook": 86400,
    "template": 43200,
    "metric": 30,
    "operational": 300,
}


def resolve_retrieval_ttl(
    *,
    collection: str | None = None,
    document_type: str | None = None,
    settings: Settings | None = None,
) -> int:
    s = settings or get_settings()
    if document_type:
        dt = document_type.lower().strip()
        if dt in _TTL_BY_DOC_TYPE:
            return _TTL_BY_DOC_TYPE[dt]

    coll = (collection or "").lower()
    for hint, ttl in _TTL_BY_COLLECTION_HINT.items():
        if hint in coll:
            return ttl

    if s.rag_cache_ttl_seconds > 0:
        return s.rag_cache_ttl_seconds
    return 300


def semantic_index_ttl(settings: Settings | None = None) -> int:
    s = settings or get_settings()
    return max(s.rag_cache_ttl_seconds, 3600)
