"""Enterprise context compression: semantic dedup, relevance, token budget, target ratio."""

from __future__ import annotations

import re
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.prompts.optimizer import compress_whitespace, estimate_tokens
from app.rag.context_compression import _compress_chunk_text
from app.schemas.rag import RAGChunk
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)

_WORD = re.compile(r"\w+", re.UNICODE)
_SENT_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def _token_set(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2}


def semantic_deduplicate_chunks(chunks: list[RAGChunk], *, jaccard_threshold: float = 0.72) -> list[RAGChunk]:
    """Remove chunks with high lexical overlap (runbooks / procedures repeated)."""
    kept: list[RAGChunk] = []
    seen_sets: list[set[str]] = []
    for c in sorted(chunks, key=lambda x: x.score, reverse=True):
        tokens = _token_set(c.text or "")
        if not tokens:
            continue
        duplicate = False
        for prior in seen_sets:
            union = tokens | prior
            if not union:
                continue
            jaccard = len(tokens & prior) / len(union)
            if jaccard >= jaccard_threshold:
                duplicate = True
                break
        if duplicate:
            continue
        seen_sets.append(tokens)
        kept.append(c)
    return kept


def _query_relevance_boost(query: str, chunk: RAGChunk) -> float:
    if not query:
        return chunk.score
    q_tokens = _token_set(query)
    if not q_tokens:
        return chunk.score
    c_tokens = _token_set(chunk.text or "")
    overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
    return chunk.score * 0.7 + overlap * 0.3


def compress_chunks_enterprise(
    chunks: list[RAGChunk],
    *,
    query: str = "",
    max_chars: int,
    max_chunks: int,
    target_ratio: float = 0.5,
    settings: Settings | None = None,
) -> tuple[list[RAGChunk], dict[str, Any]]:
    """
    Full compression pipeline for LLM context.
    Target: at least `target_ratio` token reduction when possible.
    """
    s = settings or get_settings()
    if not chunks:
        return [], {"tokens_before": 0, "tokens_after": 0, "ratio": 0.0, "removed": 0}

    deduped = semantic_deduplicate_chunks(chunks)
    dedup_removed = len(chunks) - len(deduped)
    if dedup_removed > 0:
        metrics_registry.semantic_dedup_savings.inc(dedup_removed)
    scored = sorted(
        deduped,
        key=lambda c: _query_relevance_boost(query, c),
        reverse=True,
    )[: max(max_chunks * 2, max_chunks)]

    tokens_before = sum(estimate_tokens(c.text) for c in scored)
    out: list[RAGChunk] = []
    used_chars = 0

    for c in scored:
        if len(out) >= max_chunks:
            break
        text = _compress_chunk_text(c.text)
        block_len = len(text) + 40
        if used_chars + block_len > max_chars and out:
            break
        out.append(
            RAGChunk(
                id=c.id,
                score=c.score,
                text=text,
                metadata=dict(c.metadata),
            )
        )
        used_chars += block_len

    tokens_after = sum(estimate_tokens(c.text) for c in out)
    if tokens_before > 0 and tokens_after / tokens_before > (1.0 - target_ratio):
        target_tokens = max(1, int(tokens_before * (1.0 - target_ratio)))
        while len(out) > 1 and tokens_after > target_tokens:
            out.pop()
            tokens_after = sum(estimate_tokens(c.text) for c in out)

    ratio = 1.0 - (tokens_after / max(tokens_before, 1))
    stats = {
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "removed": len(chunks) - len(out),
        "ratio": round(max(0.0, min(1.0, ratio)), 4),
    }
    if tokens_before > 0:
        metrics_registry.rag_token_reduction.observe(stats["ratio"])
        metrics_registry.context_compression_ratio.observe(stats["ratio"])
    logger.debug("enterprise_compression", **stats)
    return out, stats


def build_compressed_context_text(chunks: list[RAGChunk], *, max_chars: int) -> str:
    """Compact operational summaries for cache + prompt layers."""
    lines: list[str] = []
    used = 0
    for i, c in enumerate(chunks):
        block = f"[{i + 1}] {compress_whitespace(c.text)}"
        if used + len(block) > max_chars:
            break
        lines.append(block)
        used += len(block) + 2
    return "\n".join(lines)
