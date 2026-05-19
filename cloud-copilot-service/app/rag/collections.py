"""Per-tenant Qdrant collection naming and lifecycle helpers."""

from uuid import UUID

from app.config.settings import Settings, get_settings

# Enterprise RAG logical collections (suffix on tenant collection)
RAG_DOCUMENT_TYPES: tuple[str, ...] = (
    "cloud_templates",
    "cloud_runbooks",
    "cloud_security",
    "terraform_modules",
    "vmware_docs",
    "proxmox_docs",
    "kubernetes_docs",
    "greenlake_docs",
    "finops_docs",
)


def rag_collection_name(tenant_id: UUID, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return f"{s.qdrant_collection_prefix}_{tenant_id.hex}"


def rag_collection_alias(document_type: str, tenant_id: UUID, settings: Settings | None = None) -> str:
    base = rag_collection_name(tenant_id, settings)
    suffix = document_type.strip().lower().replace(" ", "_")[:64]
    return f"{base}__{suffix}" if suffix else base


def tenant_collection_prefix(tenant_id: UUID, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return f"{s.qdrant_collection_prefix}_{tenant_id.hex}"


def list_tenant_collections(tenant_id: UUID, settings: Settings | None = None) -> list[str]:
    """Colecoes Qdrant do tenant (base + sufixos __ctx-*, __runbooks, etc.)."""
    from app.rag.qdrant_client import build_qdrant_client

    s = settings or get_settings()
    prefix = tenant_collection_prefix(tenant_id, s)
    client = build_qdrant_client(s)
    resp = client.get_collections()
    names = [c.name for c in resp.collections]
    return sorted(n for n in names if n == prefix or n.startswith(f"{prefix}__"))


def normalize_rag_collection_hint(
    tenant_id: UUID,
    collection: str | None,
    settings: Settings | None = None,
) -> str | None:
    """
    Normaliza metadata rag_collection do chat.

    - None / vazio: buscar em todas as colecoes do tenant.
    - Nome base sem sufixo (tenant_<hex>): trata como None (sync usa __ctx-*).
    - Nome completo (tenant_<hex>__ctx-both): devolve sufixo ctx-both.
    - Sufixo (ctx-both): mantem.
    """
    if collection is None:
        return None
    raw = str(collection).strip()
    if not raw:
        return None
    s = settings or get_settings()
    prefix = tenant_collection_prefix(tenant_id, s)
    base = rag_collection_name(tenant_id, s)
    if raw == base or raw == prefix:
        return None
    if raw.startswith(f"{prefix}__"):
        return raw[len(prefix) + 2 :]
    return raw
