"""Embedding provider factory (OpenAI default; extensible for BGE/E5/Jina)."""

from __future__ import annotations

import hashlib
import logging
import time
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Sequence

from app.config.settings import Settings, get_settings
from app.rag.embeddings import embedding_vector_size, get_openai_embeddings

logger = logging.getLogger(__name__)


class EmbeddingProvider(ABC):
    model_name: str

    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        ...

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        ...


class OpenAIEmbeddingProvider(EmbeddingProvider):
    def __init__(self, settings: Settings, *, api_key: str | None = None) -> None:
        self._settings = settings
        self._api_key = api_key
        self._client = get_openai_embeddings(settings, api_key=api_key)
        self.model_name = settings.rag_embedding_model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._client.embed_documents(list(texts))

    def embed_query(self, text: str) -> list[float]:
        return self._client.embed_query(text)


@lru_cache(maxsize=4)
def get_embedding_provider(
    provider: str,
    settings_id: int,
    api_key_fingerprint: str,
) -> EmbeddingProvider:
    settings = get_settings()
    key = api_key_fingerprint or "default"
    resolved_key = key if key != "default" else None
    if provider in ("openai", "default", ""):
        return OpenAIEmbeddingProvider(settings, api_key=resolved_key)
    logger.warning("embedding_provider_unknown: %s — using OpenAI", provider)
    return OpenAIEmbeddingProvider(settings, api_key=resolved_key)


def resolve_provider(
    settings: Settings | None = None,
    *,
    api_key: str | None = None,
) -> EmbeddingProvider:
    s = settings or get_settings()
    if api_key:
        return OpenAIEmbeddingProvider(s, api_key=api_key)
    fp = hashlib.sha256(b"env").hexdigest()[:16]
    prov = getattr(s, "rag_embedding_provider", "openai") or "openai"
    return get_embedding_provider(prov, id(s), fp)


def embed_batch_with_retry(
    provider: EmbeddingProvider,
    texts: Sequence[str],
    *,
    batch_size: int = 32,
    max_retries: int = 3,
) -> list[list[float]]:
    out: list[list[float]] = []
    batch = list(texts)
    for i in range(0, len(batch), batch_size):
        slice_ = batch[i : i + batch_size]
        for attempt in range(max_retries):
            try:
                t0 = time.perf_counter()
                vecs = provider.embed_documents(slice_)
                logger.debug(
                    "embed_batch_ok",
                    size=len(slice_),
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )
                out.extend(vecs)
                break
            except Exception as exc:
                if attempt + 1 >= max_retries:
                    raise
                wait = 2**attempt
                logger.warning("embed_batch_retry", attempt=attempt + 1, error=str(exc))
                time.sleep(wait)
    return out


def vector_dimensions(settings: Settings | None = None) -> int:
    return embedding_vector_size(settings or get_settings())
