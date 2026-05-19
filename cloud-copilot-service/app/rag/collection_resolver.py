"""Resolve which Qdrant collections to search for a tenant."""

from __future__ import annotations

from uuid import UUID

from app.config.logging import get_logger
from app.config.settings import Settings
from app.rag.collections import list_tenant_collections, normalize_rag_collection_hint, rag_collection_name
from app.rag.qdrant_search import collection_exists

logger = get_logger(__name__)


def qdrant_collection_name(tenant_id: UUID, collection: str | None, settings: Settings) -> str:
    if collection and collection.strip():
        suffix = collection.strip().lower().replace(" ", "_")[:64]
        return f"{settings.qdrant_collection_prefix}_{tenant_id.hex}__{suffix}"
    return rag_collection_name(tenant_id, settings)


def resolve_search_collections(
    tenant_id: UUID,
    collection: str | None,
    settings: Settings,
) -> list[str]:
    hint = normalize_rag_collection_hint(tenant_id, collection, settings)
    prefix = f"{settings.qdrant_collection_prefix}_{tenant_id.hex}"

    if hint:
        named = qdrant_collection_name(tenant_id, hint, settings)
        if collection_exists(named, settings):
            return [named]
        if hint.startswith(f"{prefix}__") and collection_exists(hint, settings):
            return [hint]
        if hint == prefix and collection_exists(hint, settings):
            return [hint]
        logger.warning(
            "rag_collection_missing_fallback",
            requested=named,
            tenant_id=str(tenant_id),
        )

    try:
        existing = list_tenant_collections(tenant_id, settings)
    except Exception as exc:
        err = str(exc)
        if "already accessed" in err or "AlreadyLocked" in err:
            logger.error(
                "rag_qdrant_lock",
                error=err,
                hint="Execute scripts/restart_dev.ps1 e use um unico uvicorn (sem --reload).",
            )
        else:
            logger.warning("rag_list_collections_failed", error=err)
        existing = []

    existing = [c for c in existing if collection_exists(c, settings)]
    return existing if existing else []
