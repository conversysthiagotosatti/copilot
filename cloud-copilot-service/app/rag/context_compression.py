"""Context compression before LLM: dedupe, trim, relevance scoring."""

from __future__ import annotations

import re

from app.prompts.optimizer import compress_whitespace, estimate_tokens
from app.schemas.rag import RAGChunk

_SENT_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def compress_chunks_for_llm(
    chunks: list[RAGChunk],
    *,
    max_chars: int,
    max_chunks: int,
) -> tuple[list[RAGChunk], dict[str, int]]:
    """
    Deduplicate, score by similarity, compress text, enforce budget.
    Returns compressed chunks + stats (tokens_before, tokens_after, removed).
    """
    if not chunks:
        return [], {"tokens_before": 0, "tokens_after": 0, "removed": 0}

    seen: set[str] = set()
    unique: list[RAGChunk] = []
    for c in sorted(chunks, key=lambda x: x.score, reverse=True):
        key = compress_whitespace(c.text).lower()[:400]
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(c)

    unique = unique[:max_chunks]
    tokens_before = sum(estimate_tokens(c.text) for c in unique)

    out: list[RAGChunk] = []
    used_chars = 0
    for c in unique:
        text = _compress_chunk_text(c.text)
        block_len = len(text) + 48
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
    return out, {
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "removed": len(chunks) - len(out),
    }


def _compress_chunk_text(text: str) -> str:
    t = compress_whitespace(text)
    if len(t) <= 1800:
        return t
    parts = _SENT_BOUNDARY.split(t)
    acc: list[str] = []
    n = 0
    for p in parts:
        if n + len(p) > 1600:
            break
        acc.append(p)
        n += len(p)
    return " ".join(acc).strip() or t[:1600]
