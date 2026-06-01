"""
Hybrid search: dense (Qdrant) + BM25 + keyword overlap fusion.
Sparse vectors in Qdrant can be added later; post-retrieval hybrid matches enterprise MVP.
"""

from __future__ import annotations

import re
from typing import Any

from app.config.logging import get_logger
from app.rag.hybrid_retrieval import bm25_scores, hybrid_merge_chunks, reciprocal_rank_fusion

logger = get_logger(__name__)

_TOKEN = re.compile(r"[a-zA-Z0-9_./-]{2,}", re.I)


def _keyword_overlap_score(query: str, text: str) -> float:
    q_tokens = {t.lower() for t in _TOKEN.findall(query or "")}
    d_tokens = {t.lower() for t in _TOKEN.findall(text or "")}
    if not q_tokens:
        return 0.0
    hit = len(q_tokens & d_tokens)
    return hit / max(len(q_tokens), 1)


def hybrid_search_chunks(
    chunks: list[Any],
    query: str,
    *,
    rrf_k: int = 60,
    keyword_weight: float = 0.35,
    sparse_weight: float = 0.15,
) -> list[Any]:
    """
    Fuse dense ranking, BM25, and keyword overlap via RRF.
    """
    if not chunks or not (query or "").strip():
        return chunks

    chunks = hybrid_merge_chunks(
        chunks,
        query,
        rrf_k=rrf_k,
        keyword_weight=keyword_weight,
    )

    texts = [getattr(c, "text", "") or "" for c in chunks]
    keys = [re.sub(r"\s+", " ", t.strip().lower())[:400] for t in texts]

    kw_scores = [_keyword_overlap_score(query, t) for t in texts]
    sem_order = sorted(range(len(chunks)), key=lambda i: chunks[i].score, reverse=True)
    sem_ranked = [keys[i] for i in sem_order]
    kw_order = sorted(range(len(chunks)), key=lambda i: kw_scores[i], reverse=True)
    kw_ranked = [keys[i] for i in kw_order]

    bm25 = bm25_scores(query, texts)
    bm_order = sorted(range(len(chunks)), key=lambda i: bm25[i], reverse=True)
    bm_ranked = [keys[i] for i in bm_order]

    fused = reciprocal_rank_fusion([sem_ranked, kw_ranked, bm_ranked], k=rrf_k)
    for i, chunk in enumerate(chunks):
        key = keys[i]
        bonus = fused.get(key, 0.0) + sparse_weight * kw_scores[i]
        chunk.score = float(chunk.score) * (1 - keyword_weight) + bonus * keyword_weight

    chunks.sort(key=lambda c: c.score, reverse=True)
    return chunks
