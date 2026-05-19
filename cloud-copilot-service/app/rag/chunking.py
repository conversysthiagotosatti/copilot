"""Chunking por contexto: seções Markdown (hierarquia de títulos) ou parágrafos; blocos grandes com janela + overlap."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

_HEADER = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_RULE_LINE = re.compile(r"^(\*{3,}|-{3,}|_{3,})\s*$")


@dataclass(frozen=True, slots=True)
class ContextChunk:
    """Um trecho alinhado a um contexto (seção / parágrafo)."""

    text: str
    context_path: str = ""
    section_title: str | None = None


def _chunk_oversized(text: str, *, max_chars: int, overlap: int) -> Iterator[str]:
    """Janela deslizante dentro de um mesmo contexto (preserva overlap entre partes)."""
    if max_chars <= 0:
        return
    t = text.strip()
    if not t:
        return
    start = 0
    n = len(t)
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            cut = t.rfind(" ", start, end)
            if cut > start + max_chars // 2:
                end = cut
        piece = t[start:end].strip()
        if piece:
            yield piece
        if end >= n:
            break
        start = max(end - overlap, start + 1)


def _chunk_fixed_windows(
    text: str,
    *,
    max_chars: int = 1200,
    overlap: int = 150,
) -> Iterator[str]:
    """Modo legado: apenas tamanho fixo + overlap."""
    yield from _chunk_oversized(text, max_chars=max_chars, overlap=overlap)


def _path_from_stack(stack: list[tuple[int, str]]) -> str:
    return " > ".join(title for _, title in stack) if stack else ""


def _split_markdown_sections(text: str) -> list[tuple[str, str | None, str]]:
    """
    Parte o texto em seções delimitadas por cabeçalhos ATX (# ...).
    Retorna tuplas (context_path, section_title, corpo) — corpo inclui a linha do cabeçalho.
    """
    lines = text.splitlines()
    out: list[tuple[str, str | None, str]] = []
    buffer: list[str] = []
    stack: list[tuple[int, str]] = []

    def flush() -> None:
        nonlocal buffer
        raw = "\n".join(buffer).strip()
        if not raw:
            buffer = []
            return
        path = _path_from_stack(stack)
        title = stack[-1][1] if stack else None
        out.append((path, title, raw))
        buffer = []

    for line in lines:
        m = _HEADER.match(line)
        if m:
            flush()
            level = len(m.group(1))
            title = (m.group(2) or "").strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            buffer.append(line)
        else:
            buffer.append(line)
    flush()
    return out


def _has_markdown_headers(text: str) -> bool:
    return any(_HEADER.match(line) for line in text.splitlines())


def _split_by_horizontal_rules(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        if _RULE_LINE.match(line.strip()) and buf:
            piece = "\n".join(buf).strip()
            if piece:
                parts.append(piece)
            buf = []
        else:
            buf.append(line)
    if buf:
        piece = "\n".join(buf).strip()
        if piece:
            parts.append(piece)
    return parts if len(parts) > 1 else []


def _split_paragraphs(text: str) -> list[str]:
    blocks = re.split(r"\n\s*\n+", text.strip())
    return [b.strip() for b in blocks if b.strip()]


def chunk_by_context(
    text: str,
    *,
    max_chars: int = 1200,
    overlap: int = 150,
) -> Iterator[ContextChunk]:
    """
    Prioridade:
    1) Seções Markdown (hierarquia # / ## / ### em context_path);
    2) Senão, blocos separados por linha ---/***;
    3) Senão, parágrafos (linha em branco);
    Em cada bloco, se exceder max_chars, aplica janelas com overlap mantendo o mesmo context_path/título.
    """
    t = (text or "").strip()
    if not t:
        return

    sections: list[tuple[str, str | None, str]]

    if _has_markdown_headers(t):
        sections = _split_markdown_sections(t)
    else:
        rule_parts = _split_by_horizontal_rules(t)
        if rule_parts:
            sections = [("", None, p) for p in rule_parts]
        else:
            sections = [("", None, p) for p in _split_paragraphs(t)]

    if not sections:
        sections = [("", None, t)]

    for path, title, body in sections:
        if len(body) <= max_chars:
            yield ContextChunk(text=body, context_path=path, section_title=title)
            continue
        for i, piece in enumerate(_chunk_oversized(body, max_chars=max_chars, overlap=overlap)):
            yield ContextChunk(
                text=piece,
                context_path=path,
                section_title=(f"{title} (parte {i + 1})" if title else f"parte {i + 1}"),
            )


def chunk_text(
    text: str,
    *,
    max_chars: int = 1200,
    overlap: int = 150,
    strategy: Literal["context", "fixed"] = "context",
) -> Iterator[str]:
    """
    `context` (default): chunk por seção Markdown / regra / parágrafo, com subdivisão por tamanho.
    `fixed`: apenas janelas fixas (comportamento antigo).
    """
    if strategy == "fixed":
        yield from _chunk_fixed_windows(text, max_chars=max_chars, overlap=overlap)
        return
    for cc in chunk_by_context(text, max_chars=max_chars, overlap=overlap):
        yield cc.text
