"""Structural parsing: headings, sections, paragraphs (no fixed char splits)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
_HRULE = re.compile(r"^\s*(?:---|\*\*\*|___)\s*$", re.MULTILINE)


@dataclass(slots=True)
class DocumentSection:
    section: str
    subsection: str
    title: str
    level: int
    paragraphs: list[str] = field(default_factory=list)
    content_type: str = "prose"


def _split_paragraphs(block: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\n\s*\n+", block or "") if p.strip()]
    out: list[str] = []
    for p in parts:
        if _HRULE.match(p):
            continue
        if len(p) < 3:
            continue
        out.append(p)
    return out


def parse_structural_document(text: str) -> list[DocumentSection]:
    """
    Split document by Markdown headings; fallback to horizontal rules / paragraphs.
    """
    t = (text or "").strip()
    if not t:
        return []

    if not _HEADING.search(t):
        blocks = _HRULE.split(t)
        if len(blocks) > 1:
            sections: list[DocumentSection] = []
            for i, block in enumerate(blocks):
                paras = _split_paragraphs(block)
                if not paras:
                    continue
                sections.append(
                    DocumentSection(
                        section="Bloco",
                        subsection=f"Parte {i + 1}",
                        title=f"Parte {i + 1}",
                        level=1,
                        paragraphs=paras,
                    )
                )
            if sections:
                return sections
        paras = _split_paragraphs(t)
        if paras:
            return [
                DocumentSection(
                    section="Documento",
                    subsection="",
                    title="Conteúdo",
                    level=1,
                    paragraphs=paras,
                )
            ]
        return []

    sections: list[DocumentSection] = []
    matches = list(_HEADING.finditer(t))
    path_stack: list[tuple[int, str]] = []

    for idx, m in enumerate(matches):
        level = len(m.group(1))
        heading = (m.group(2) or "").strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(t)
        body = t[start:end].strip()

        while path_stack and path_stack[-1][0] >= level:
            path_stack.pop()
        path_stack.append((level, heading))

        section = path_stack[0][1] if path_stack else heading
        subsection = path_stack[1][1] if len(path_stack) > 1 else ""
        title = heading

        paras = _split_paragraphs(body)
        if not paras and body:
            paras = [body[:8000]]
        if not paras:
            continue

        ctype = "code" if "```" in body else "prose"
        sections.append(
            DocumentSection(
                section=section,
                subsection=subsection,
                title=title,
                level=level,
                paragraphs=paras,
                content_type=ctype,
            )
        )
    return sections
