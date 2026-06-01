"""Maximum Marginal Relevance — reduce redundant chunks."""

from __future__ import annotations

import re

from app.schemas.rag import RAGChunk

_TOKEN = re.compile(r"[a-z0-9_./-]+", re.I)


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN.findall(text or "") if len(t) > 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def mmr_select(
    chunks: list[RAGChunk],
    query: str,
    *,
    k: int,
    lambda_mult: float = 0.72,
    similarity_threshold: float = 0.85,
) -> list[RAGChunk]:
    """Greedy MMR on token Jaccard (no extra embedding API)."""
    if not chunks or k <= 0:
        return []
    if len(chunks) <= k:
        return list(chunks)

    q_tokens = _tokens(query)
    remaining = list(chunks)
    selected: list[RAGChunk] = []
    selected_tokens: list[set[str]] = []

    while remaining and len(selected) < k:
        best_idx = 0
        best_score = -1.0
        for i, c in enumerate(remaining):
            rel = float(c.score)
            if q_tokens:
                ct = _tokens(c.text)
                rel = rel * 0.7 + _jaccard(q_tokens, ct) * 0.3
            redundancy = 0.0
            ct = _tokens(c.text)
            for st in selected_tokens:
                redundancy = max(redundancy, _jaccard(ct, st))
            mmr = lambda_mult * rel - (1.0 - lambda_mult) * redundancy
            if mmr > best_score:
                best_score = mmr
                best_idx = i
        pick = remaining.pop(best_idx)
        pt = _tokens(pick.text)
        if selected_tokens and any(_jaccard(pt, st) >= similarity_threshold for st in selected_tokens):
            continue
        selected.append(pick)
        selected_tokens.append(pt)

    return selected
