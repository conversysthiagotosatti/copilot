"""Embedding cache: Redis + in-memory, hash-based deduplication."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.cache.performance_cache import cache_get, cache_key, cache_set
from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_MEM_VECTORS: dict[str, tuple[float, list[float]]] = {}


def _embed_key(model: str, text: str) -> str:
    digest = hashlib.sha256(f"{model}|{text.strip().lower()[:2000]}".encode()).hexdigest()[:32]
    return cache_key("emb", model, digest)


def embed_query_sync(
    text: str,
    settings: Settings | None = None,
    *,
    api_key: str | None = None,
) -> list[float]:
    """Sync embed for use inside asyncio.to_thread / thread pool."""
    s = settings or get_settings()
    model = s.rag_embedding_model
    key = _embed_key(model, text)

    entry = _MEM_VECTORS.get(key)
    if entry and time.monotonic() < entry[0]:
        from app.telemetry.metrics import metrics_registry

        metrics_registry.cache_ops.labels(layer="embedding", result="hit").inc()
        from app.enterprise_optimization.cache_metrics import record_embedding_cache_hit

        record_embedding_cache_hit(hit=True, settings=s)
        return entry[1]

    from app.rag.embeddings import get_openai_embeddings

    emb = get_openai_embeddings(s, api_key=api_key)
    vec = emb.embed_query(text.strip())
    _MEM_VECTORS[key] = (time.monotonic() + s.rag_embedding_cache_ttl_seconds, vec)
    from app.telemetry.metrics import metrics_registry

    metrics_registry.cache_ops.labels(layer="embedding", result="miss").inc()
    from app.enterprise_optimization.cache_metrics import record_embedding_cache_hit

    record_embedding_cache_hit(hit=False, settings=s)
    return vec


async def embed_query_cached(
    text: str,
    settings: Settings | None = None,
    *,
    api_key: str | None = None,
) -> list[float]:
    s = settings or get_settings()
    if not s.rag_embedding_cache_enabled:
        import asyncio

        return await asyncio.to_thread(embed_query_sync, text, s, api_key=api_key)

    model = s.rag_embedding_model
    key = _embed_key(model, text)
    raw = await cache_get(key, settings=s)
    if raw:
        try:
            vec = json.loads(raw)
            if isinstance(vec, list) and vec:
                from app.telemetry.metrics import metrics_registry

                metrics_registry.cache_ops.labels(layer="embedding", result="hit").inc()
                from app.enterprise_optimization.cache_metrics import record_embedding_cache_hit

                record_embedding_cache_hit(hit=True, settings=s)
                return [float(x) for x in vec]
        except json.JSONDecodeError:
            pass

    import asyncio

    vec = await asyncio.to_thread(embed_query_sync, text, s, api_key=api_key)
    if s.performance_cache_enabled:
        await cache_set(
            key,
            json.dumps(vec),
            ttl_seconds=s.rag_embedding_cache_ttl_seconds,
            settings=s,
        )
    return vec
