"""Semantic reranking: re-score retrieved chunks with query↔chunk embedding similarity."""

from __future__ import annotations

import asyncio
import time

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.embedding_cache import embed_query_cached
from app.rag.semantic_grounding import cosine_similarity
from app.schemas.rag import RAGChunk
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)


async def semantic_rerank_chunks(
    query: str,
    chunks: list[RAGChunk],
    *,
    api_key: str | None = None,
    settings: Settings | None = None,
    top_k: int | None = None,
) -> list[RAGChunk]:
    """Blend vector retrieval score with semantic query-chunk similarity."""
    s = settings or get_settings()
    if not chunks or not getattr(s, "rag_semantic_rerank_enabled", True):
        return chunks
    if not (query or "").strip():
        return chunks

    t0 = time.perf_counter()
    q = query.strip()[:4000]
    texts = [q] + [(c.text or "")[:4000] for c in chunks]
    try:
        vectors = await asyncio.gather(
            *[embed_query_cached(t, settings=s, api_key=api_key) for t in texts]
        )
    except Exception as exc:
        logger.warning("semantic_rerank_embed_failed", error=str(exc))
        return chunks

    qv = vectors[0]
    if not qv:
        return chunks

    weight = float(getattr(s, "rag_semantic_rerank_weight", 0.55))
    rescored: list[RAGChunk] = []
    for i, chunk in enumerate(chunks):
        cv = vectors[i + 1] if i + 1 < len(vectors) else None
        sem = cosine_similarity(qv, cv) if cv else 0.0
        blended = (1.0 - weight) * float(chunk.score) + weight * sem
        rescored.append(
            RAGChunk(
                id=chunk.id,
                text=chunk.text,
                score=round(blended, 4),
                metadata={**chunk.metadata, "semantic_rerank": round(sem, 4), "retrieval_score": chunk.score},
            )
        )
    rescored.sort(key=lambda c: c.score, reverse=True)
    k = top_k or int(getattr(s, "rag_llm_top_k", 4))
    metrics_registry.rag_rerank_latency.observe(time.perf_counter() - t0)
    return rescored[:k]


def semantic_rerank_chunks_sync(
    query: str,
    chunks: list[RAGChunk],
    *,
    api_key: str | None = None,
    settings: Settings | None = None,
    top_k: int | None = None,
) -> list[RAGChunk]:
    """Sync wrapper for pipeline thread pool."""
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            semantic_rerank_chunks(
                query, chunks, api_key=api_key, settings=settings, top_k=top_k
            )
        )
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(
            asyncio.run,
            semantic_rerank_chunks(query, chunks, api_key=api_key, settings=settings, top_k=top_k),
        ).result()
