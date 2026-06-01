"""Semantic context compression: dedupe and prune before LLM."""

from __future__ import annotations

import re
from typing import Any

from app.schemas.rag import RAGChunk

_SIM_KEY = re.compile(r"\s+")


def _normalize_key(text: str) -> str:
    return _SIM_KEY.sub(" ", (text or "").strip().lower())[:500]


def compress_context_semantic(
    chunks: list[RAGChunk],
    query: str,
    *,
    max_chunks: int,
    max_chars: int,
    min_score: float = 0.0,
) -> tuple[list[RAGChunk], dict[str, Any]]:
    if not chunks:
        return [], {"chunks_in": 0, "chunks_out": 0, "compression_ratio": 0.0}

    seen: set[str] = set()
    filtered: list[RAGChunk] = []
    for c in chunks:
        if c.score < min_score:
            continue
        key = _normalize_key(c.text)
        if key in seen:
            continue
        seen.add(key)
        filtered.append(c)

    filtered.sort(key=lambda x: x.score, reverse=True)
    q_tokens = set(_normalize_key(query).split())

    def relevance(c: RAGChunk) -> float:
        t_tokens = set(_normalize_key(c.text).split())
        overlap = len(q_tokens & t_tokens) / max(len(q_tokens), 1) if q_tokens else 0
        return c.score * 0.7 + overlap * 0.3

    filtered.sort(key=relevance, reverse=True)

    out: list[RAGChunk] = []
    total_chars = 0
    for c in filtered:
        if len(out) >= max_chunks:
            break
        tlen = len(c.text)
        if total_chars + tlen > max_chars and out:
            break
        out.append(c)
        total_chars += tlen

    ratio = 1.0 - (len(out) / max(len(chunks), 1))
    return out, {
        "chunks_in": len(chunks),
        "chunks_out": len(out),
        "chars_after": total_chars,
        "compression_ratio": max(0.0, min(1.0, ratio)),
    }
