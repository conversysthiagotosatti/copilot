"""Contextual retrieval: breadcrumb injection before embedding."""

from __future__ import annotations


def semantic_breadcrumb(
    *,
    document_name: str,
    section: str,
    subsection: str = "",
    title: str = "",
) -> str:
    parts = [document_name.strip() or "Documento"]
    if section:
        parts.append(section.strip())
    if subsection:
        parts.append(subsection.strip())
    if title and title not in parts:
        parts.append(title.strip())
    return " > ".join(parts)


def build_contextual_text(
    content: str,
    *,
    document_name: str,
    section: str,
    subsection: str = "",
    title: str = "",
) -> str:
    crumb = semantic_breadcrumb(
        document_name=document_name,
        section=section,
        subsection=subsection,
        title=title,
    )
    body = (content or "").strip()
    return f"{crumb}:\n{body}"
