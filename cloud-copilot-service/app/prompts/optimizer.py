"""Prompt compression, deduplication, and token budgeting."""

from __future__ import annotations

import re
from typing import Iterable


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def compress_whitespace(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def deduplicate_sections(parts: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        key = compress_whitespace(p).lower()[:400]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(p.strip())
    return out


def truncate_to_token_budget(text: str, max_tokens: int) -> str:
    if max_tokens <= 0:
        return ""
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit("\n", 1)[0] + "\n…[truncated]"


def optimize_rag_context(
    chunks: Iterable[tuple[str, float]],
    *,
    max_chars: int,
    max_chunks: int,
) -> str:
    """Build compact RAG context: dedupe, cap chunks, enforce char budget."""
    unique: list[tuple[str, float]] = []
    seen: set[str] = set()
    for text, score in chunks:
        t = compress_whitespace(text)
        if not t:
            continue
        key = t.lower()[:400]
        if key in seen:
            continue
        seen.add(key)
        unique.append((t, score))
    unique.sort(key=lambda x: x[1], reverse=True)
    unique = unique[:max_chunks]

    lines: list[str] = []
    used = 0
    for i, (text, score) in enumerate(unique):
        block = f"[{i + 1}] score={score:.2f}\n{text}"
        if used + len(block) > max_chars:
            break
        lines.append(block)
        used += len(block) + 1
    return "\n\n".join(lines)
