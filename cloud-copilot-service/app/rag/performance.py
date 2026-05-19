"""RAG retrieval performance: parallel search, rerank, cache keys."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections.abc import Callable
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings
from app.schemas.rag import RAGChunk

logger = get_logger(__name__)

_VECTORSTORE_CACHE: dict[str, object] = {}


def get_cached_vectorstore(cache_key: str, factory):
    if cache_key not in _VECTORSTORE_CACHE:
        _VECTORSTORE_CACHE[cache_key] = factory()
    return _VECTORSTORE_CACHE[cache_key]


def parallel_similarity_search(
    jobs: list[tuple[str, Callable[[], list[tuple[Any, float]]]]],
    *,
    max_workers: int = 8,
) -> list[list[tuple[Any, float]]]:
    """Run per-collection similarity searches in parallel (sync, inside thread pool)."""
    if len(jobs) <= 1:
        return [fn() for _, fn in jobs]

    batches: list[list[tuple[Any, float]]] = [[] for _ in jobs]
    with ThreadPoolExecutor(max_workers=min(max_workers, len(jobs))) as pool:
        future_map = {pool.submit(fn): idx for idx, (_, fn) in enumerate(jobs)}
        for fut in as_completed(future_map):
            idx = future_map[fut]
            try:
                batches[idx] = fut.result()
            except Exception as exc:
                logger.warning("parallel_rag_search_failed", index=idx, error=str(exc))
                batches[idx] = []
    return batches


def _merge_scored_docs(batches: list[list[tuple[Any, float]]], top_k: int) -> list[tuple[Any, float]]:
    best: dict[str, tuple[Any, float]] = {}
    for batch in batches:
        for doc, score in batch:
            key = getattr(doc, "page_content", str(doc))
            if key not in best or score > best[key][1]:
                best[key] = (doc, score)
    return sorted(best.values(), key=lambda x: x[1], reverse=True)[:top_k]


def _docs_to_chunks(results: list[tuple[Any, float]]) -> list[RAGChunk]:
    import uuid

    out: list[RAGChunk] = []
    for doc, score in results:
        meta = dict(getattr(doc, "metadata", None) or {})
        text = getattr(doc, "page_content", "") or str(meta.get("text", ""))
        out.append(
            RAGChunk(
                id=str(meta.get("document_id", uuid.uuid4())),
                score=float(score),
                text=text,
                metadata={k: v for k, v in meta.items() if k != "text"},
            )
        )
    return out


def merge_and_rerank(
    batches: list[list[tuple[Any, float]]],
    *,
    retrieve_k: int,
    llm_k: int,
    min_score: float,
) -> list[RAGChunk]:
    """Merge by content, filter by score, return top llm_k for the prompt."""
    merged = _merge_scored_docs(batches, retrieve_k)
    chunks = _docs_to_chunks(merged)
    filtered = [c for c in chunks if c.score >= min_score]
    filtered.sort(key=lambda c: c.score, reverse=True)
    return filtered[:llm_k]


def deduplicate_chunks(chunks: list[RAGChunk]) -> list[RAGChunk]:
    seen: set[str] = set()
    out: list[RAGChunk] = []
    for c in chunks:
        norm = re.sub(r"\s+", " ", (c.text or "").strip().lower())[:500]
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(c)
    return out


def retrieval_cache_key(
    tenant_id: str,
    query: str,
    collection: str | None,
    retrieve_k: int,
    llm_k: int,
) -> str:
    from app.cache.performance_cache import cache_key

    return cache_key(
        "rag",
        tenant_id,
        (collection or "*").lower(),
        str(retrieve_k),
        str(llm_k),
        query.strip().lower()[:512],
    )
