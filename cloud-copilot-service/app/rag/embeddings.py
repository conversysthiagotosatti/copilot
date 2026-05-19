"""Embeddings OpenAI via LangChain (text-embedding-3-large → Qdrant)."""

from __future__ import annotations

from app.config.settings import Settings, get_settings

# Dimensao padrao do modelo text-embedding-3-large
EMBEDDING_MODEL_LARGE_DIM = 3072


def get_openai_embeddings(settings: Settings | None = None, *, api_key: str | None = None):
    from langchain_openai import OpenAIEmbeddings

    s = settings or get_settings()
    resolved = (api_key or "").strip()
    if not resolved and s.openai_api_key:
        resolved = s.openai_api_key.get_secret_value().strip()
    if not resolved:
        raise ValueError("OPENAI_API_KEY nao configurada para embeddings RAG.")
    kwargs: dict = {"model": s.rag_embedding_model, "api_key": resolved}
    dims = int(s.rag_embedding_dimensions or 0)
    if dims > 0:
        kwargs["dimensions"] = dims
    return OpenAIEmbeddings(**kwargs)


def embedding_vector_size(settings: Settings | None = None) -> int:
    s = settings or get_settings()
    if s.rag_embedding_dimensions and s.rag_embedding_dimensions > 0:
        return int(s.rag_embedding_dimensions)
    model = (s.rag_embedding_model or "").lower()
    if "large" in model:
        return EMBEDDING_MODEL_LARGE_DIM
    if "small" in model:
        return 1536
    return EMBEDDING_MODEL_LARGE_DIM


def openai_rag_configured(api_key: str | None = None) -> bool:
    if (api_key or "").strip():
        return True
    s = get_settings()
    return bool(s.openai_api_key and s.openai_api_key.get_secret_value().strip())


def qdrant_rag_configured() -> bool:
    from app.rag.qdrant_client import effective_qdrant_mode, resolve_qdrant_path

    s = get_settings()
    if effective_qdrant_mode(s) == "local":
        return resolve_qdrant_path(s) is not None
    return bool((s.qdrant_url or "").strip())
