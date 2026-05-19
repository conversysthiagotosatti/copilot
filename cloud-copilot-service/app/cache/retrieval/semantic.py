"""Semantic similarity index — embedding-based reuse per tenant scope."""

from __future__ import annotations

import json
from difflib import SequenceMatcher
from typing import Any, Awaitable, Callable

from app.cache.retrieval.fingerprint import normalize_query
from app.cache.retrieval.keys import CacheScope, semantic_index_key
from app.cache.retrieval.semantic_engine import SimilarityMatch, classify_reuse_tier, cosine_similarity
from app.config.logging import get_logger

logger = get_logger(__name__)

_MAX_INDEX_ENTRIES = 128

ReadIndexFn = Callable[[str], Awaitable[str | None]]
WriteIndexFn = Callable[[str, str, int], Awaitable[None]]


def text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


class SemanticIndex:
    """Per-scope index: normalized query + full embedding vector -> context cache key."""

    def __init__(self, scope: CacheScope) -> None:
        self._scope = scope
        self._key = semantic_index_key(scope)

    async def find_similar(
        self,
        query: str,
        *,
        embedding: list[float] | None,
        partial_threshold: float,
        high_threshold: float,
        exact_threshold: float,
        text_fallback_threshold: float,
        intent_threshold: float = 0.80,
        get_entry_fn,
    ) -> SimilarityMatch | None:
        norm = normalize_query(query)
        raw = await get_entry_fn(self._key)
        if not raw:
            return None
        try:
            entries: list[dict[str, Any]] = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(entries, list):
            return None

        best: SimilarityMatch | None = None
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ctx_key = entry.get("ctx_key")
            if not ctx_key:
                continue

            score = 0.0
            if embedding and entry.get("embedding"):
                try:
                    emb = [float(x) for x in entry["embedding"]]
                    score = cosine_similarity(embedding, emb)
                except (TypeError, ValueError):
                    score = 0.0
            if score < partial_threshold:
                score = max(score, text_similarity(norm, entry.get("q_norm") or ""))

            tier = classify_reuse_tier(
                score,
                exact_threshold=exact_threshold,
                high_threshold=high_threshold,
                partial_threshold=partial_threshold,
                intent_threshold=intent_threshold,
            )
            if tier.value == "none":
                continue
            if embedding and score < text_fallback_threshold and not entry.get("embedding"):
                continue

            cached = await get_entry_fn(ctx_key)
            if cached is None:
                continue
            if best is None or score > best.score:
                best = SimilarityMatch(cache_key=ctx_key, score=score, tier=tier)

        return best

    async def register(
        self,
        *,
        query: str,
        ctx_key: str,
        embedding: list[float] | None,
        read_index: ReadIndexFn,
        write_index: WriteIndexFn,
        ttl_seconds: int,
    ) -> None:
        norm = normalize_query(query)
        raw = await read_index(self._key)
        entries: list[dict[str, Any]] = []
        if raw:
            try:
                entries = json.loads(raw) if isinstance(raw, str) else list(raw)
            except (json.JSONDecodeError, TypeError):
                entries = []
        if not isinstance(entries, list):
            entries = []

        entries = [e for e in entries if e.get("ctx_key") != ctx_key]
        from app.cache.retrieval.fingerprint import normalized_fingerprint

        entry: dict[str, Any] = {
            "q_norm": norm,
            "ctx_key": ctx_key,
            "norm_sig": normalized_fingerprint(query),
        }
        if embedding:
            entry["embedding"] = [round(float(x), 6) for x in embedding]
        entries.append(entry)
        entries = entries[-_MAX_INDEX_ENTRIES:]
        await write_index(self._key, json.dumps(entries, separators=(",", ":")), ttl_seconds)
