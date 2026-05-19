"""Semantic chunking with protected blocks (code, terraform, yaml, procedures)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.rag.chunking import ContextChunk, chunk_by_context

_PROTECTED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"```[\s\S]*?```", re.M), "code_fence"),
    (re.compile(r"(?ms)^(?:resource|provider|module|variable|output)\s+\"[\w-]+\"", re.M), "terraform"),
    (re.compile(r"(?ms)^apiVersion:\s*\S+", re.M), "kubernetes_yaml"),
    (re.compile(r"(?ms)^(?:---|\.\.\.)\s*$", re.M), "yaml_doc"),
    (re.compile(r"(?m)^(?:\$|#)\s+\S+.*$"), "shell"),
    (re.compile(r"(?ms)^(?:\d+\.|\*|-)\s+.+$", re.M), "procedure_list"),
]


@dataclass(frozen=True, slots=True)
class SemanticBlock:
    text: str
    block_type: str
    protected: bool


def _extract_protected_blocks(text: str) -> list[SemanticBlock]:
    spans: list[tuple[int, int, str]] = []
    for pattern, label in _PROTECTED_PATTERNS:
        for m in pattern.finditer(text):
            spans.append((m.start(), m.end(), label))
    spans.sort(key=lambda x: x[0])
    merged: list[tuple[int, int, str]] = []
    for start, end, label in spans:
        if merged and start <= merged[-1][1]:
            prev_s, prev_e, prev_l = merged[-1]
            merged[-1] = (prev_s, max(prev_e, end), prev_l)
        else:
            merged.append((start, end, label))

    blocks: list[SemanticBlock] = []
    pos = 0
    for start, end, label in merged:
        if start > pos:
            gap = text[pos:start].strip()
            if gap:
                blocks.append(SemanticBlock(gap, "prose", False))
        blocks.append(SemanticBlock(text[start:end].strip(), label, True))
        pos = end
    if pos < len(text):
        tail = text[pos:].strip()
        if tail:
            blocks.append(SemanticBlock(tail, "prose", False))
    if not blocks:
        blocks.append(SemanticBlock(text.strip(), "document", False))
    return blocks


def semantic_chunk_document(
    text: str,
    *,
    max_chars: int = 900,
    overlap: int = 80,
) -> Iterator[ContextChunk]:
    """
    Chunk by semantic boundaries; never split protected blocks (split only if block > max_chars*2).
    """
    t = (text or "").strip()
    if not t:
        return

    for block in _extract_protected_blocks(t):
        if block.protected and len(block.text) <= max_chars * 2:
            yield ContextChunk(
                text=block.text,
                context_path=block.block_type,
                section_title=block.block_type.replace("_", " ").title(),
            )
            continue
        for cc in chunk_by_context(block.text, max_chars=max_chars, overlap=overlap):
            path = f"{block.block_type}>{cc.context_path}" if cc.context_path else block.block_type
            yield ContextChunk(
                text=cc.text,
                context_path=path.strip(">"),
                section_title=cc.section_title,
            )


def validate_chunks(chunks: list[ContextChunk]) -> list[str]:
    """Return validation warnings (empty chunks, huge chunks)."""
    warnings: list[str] = []
    for i, c in enumerate(chunks):
        if not (c.text or "").strip():
            warnings.append(f"chunk_{i}_empty")
        elif len(c.text) > 12000:
            warnings.append(f"chunk_{i}_oversized")
    return warnings
