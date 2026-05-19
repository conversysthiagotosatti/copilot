"""Hybrid retrieval: semantic scores + lightweight BM25 re-ranking (RRF merge)."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from app.config.logging import get_logger

logger = get_logger(__name__)

_TOKEN = re.compile(r"[a-z0-9_./-]+", re.I)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text or "") if len(t) > 1]


def bm25_scores(query: str, documents: list[str], *, k1: float = 1.2, b: float = 0.75) -> list[float]:
    """BM25 over a small candidate set (post-semantic), not full corpus."""
    if not documents:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return [0.0] * len(documents)

    doc_tokens = [_tokenize(d) for d in documents]
    n = len(documents)
    avgdl = sum(len(t) for t in doc_tokens) / max(n, 1)
    df: Counter[str] = Counter()
    for tokens in doc_tokens:
        for term in set(tokens):
            df[term] += 1

    scores: list[float] = []
    for tokens in doc_tokens:
        tf = Counter(tokens)
        dl = len(tokens)
        score = 0.0
        for term in q_tokens:
            if term not in tf:
                continue
            idf = math.log((n - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
            freq = tf[term]
            denom = freq + k1 * (1 - b + b * dl / max(avgdl, 1))
            score += idf * (freq * (k1 + 1)) / max(denom, 1e-9)
        scores.append(score)
    return scores


def _normalize(scores: list[float]) -> list[float]:
    if not scores:
        return []
    lo, hi = min(scores), max(scores)
    if hi <= lo:
        return [1.0 if s > 0 else 0.0 for s in scores]
    return [(s - lo) / (hi - lo) for s in scores]


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    *,
    k: int = 60,
) -> dict[str, float]:
    fused: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked):
            fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return fused


def hybrid_merge_chunks(
    semantic: list[Any],
    query: str,
    *,
    rrf_k: int = 60,
    keyword_weight: float = 0.35,
) -> list[Any]:
    """
    Re-score semantic chunks with BM25 on text; fuse via RRF on content keys.
    Mutates .score on chunk objects.
    """
    if not semantic or not query.strip():
        return semantic

    texts = [getattr(c, "text", "") or "" for c in semantic]
    keys = [re.sub(r"\s+", " ", t.strip().lower())[:400] for t in texts]

    sem_order = sorted(range(len(semantic)), key=lambda i: semantic[i].score, reverse=True)
    sem_ranked = [keys[i] for i in sem_order]

    bm25 = bm25_scores(query, texts)
    bm25_norm = _normalize(bm25)
    kw_order = sorted(range(len(semantic)), key=lambda i: bm25_norm[i], reverse=True)
    kw_ranked = [keys[i] for i in kw_order]

    fused = reciprocal_rank_fusion([sem_ranked, kw_ranked], k=rrf_k)
    for i, chunk in enumerate(semantic):
        base = semantic[i].score
        rrf = fused.get(keys[i], 0.0)
        kw = bm25_norm[i] if i < len(bm25_norm) else 0.0
        chunk.score = float(base * (1 - keyword_weight) + rrf * keyword_weight + kw * 0.15)

    semantic.sort(key=lambda c: c.score, reverse=True)
    return semantic
