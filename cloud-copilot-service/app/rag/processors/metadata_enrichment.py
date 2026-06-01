"""Lightweight metadata enrichment (keywords, tags, summary) without LLM."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.rag.models.chunk import PremiumChunk

_TOKEN = re.compile(r"[a-zA-ZÀ-ÿ0-9][a-zA-ZÀ-ÿ0-9_./-]{2,}")
_TECH = re.compile(
    r"\b(kubernetes|k8s|terraform|docker|api|vm|gpu|nvme|zabbix|backup|"
    r"postgres|redis|qdrant|rag|llm|python|django|fastapi)\b",
    re.I,
)


def _extract_keywords(text: str, *, max_k: int = 12) -> list[str]:
    tokens = [t.lower() for t in _TOKEN.findall(text or "") if len(t) > 2]
    stop = {
        "the", "and", "for", "com", "para", "que", "uma", "dos", "das",
        "este", "esta", "como", "nos", "nas", "por", "mais",
    }
    freq: Counter[str] = Counter()
    for tok in tokens:
        if tok in stop or tok.isdigit():
            continue
        freq[tok] += 1
    ranked = [w for w, _ in freq.most_common(max_k)]
    for m in _TECH.finditer(text or ""):
        w = m.group(1).lower()
        if w not in ranked:
            ranked.append(w)
    return ranked[:max_k]


def _infer_content_type(text: str, fallback: str) -> str:
    low = (text or "").lower()
    if "```" in text or "resource \"" in low or "apiversion:" in low:
        return "code"
    if re.search(r"\b(GET|POST|PUT|DELETE)\s+/", text):
        return "api"
    if "erro" in low or "error" in low or "exception" in low:
        return "error_log"
    return fallback or "prose"


def _summary(text: str, *, max_chars: int = 280) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars].rsplit(" ", 1)[0]
    return cut + "…"


def enrich_chunk_metadata(chunk: PremiumChunk) -> PremiumChunk:
    keywords = _extract_keywords(chunk.content)
    ctype = _infer_content_type(chunk.content, chunk.content_type)
    tags = list(chunk.tags)
    for kw in keywords[:6]:
        if kw not in tags:
            tags.append(kw)
    summary = _summary(chunk.content)
    semantic_context = chunk.semantic_context or (
        f"{chunk.document_name} > {chunk.section}"
        + (f" > {chunk.subsection}" if chunk.subsection else "")
        + f": {summary}"
    )
    chunk.keywords = keywords
    chunk.tags = tags
    chunk.content_type = ctype
    chunk.summary = summary
    chunk.semantic_context = semantic_context
    return chunk


def enrichment_stats(chunks: list[PremiumChunk]) -> dict[str, Any]:
    if not chunks:
        return {}
    types = Counter(c.content_type for c in chunks)
    return {
        "chunks": len(chunks),
        "content_types": dict(types),
        "avg_keywords": sum(len(c.keywords) for c in chunks) / len(chunks),
    }
