"""
Parent/child hierarchical chunking.
Parent: broad context for grounding. Child: granular units for retrieval.
"""

from __future__ import annotations

from typing import Any

from app.config.settings import get_settings
from app.rag.premium_chunking.contextual import build_contextual_text
from app.rag.premium_chunking.semantic_engine import SemanticChunk
from app.rag.models.chunk import (
    ChunkLevel,
    PremiumChunk,
    new_chunk_id,
    utc_now_iso,
)
from app.rag.processors.metadata_enrichment import enrich_chunk_metadata


def build_parent_child_chunks(
    semantic_chunks: list[SemanticChunk],
    *,
    document_id: str,
    document_name: str,
    source_type: str,
    language: str = "pt",
    embedding_model: str = "",
    extra_meta: dict[str, Any] | None = None,
) -> tuple[list[PremiumChunk], list[PremiumChunk]]:
    settings = get_settings()
    parent_max = int(getattr(settings, "rag_premium_parent_max_chars", 20000))
    parent_min = int(getattr(settings, "rag_premium_parent_min_chars", 6000))
    child_max = int(getattr(settings, "rag_premium_child_max_chars", 2800))
    child_min = int(getattr(settings, "rag_premium_child_min_chars", 900))

    extra = dict(extra_meta or {})
    parents: list[PremiumChunk] = []
    children: list[PremiumChunk] = []

    groups: list[list[SemanticChunk]] = []
    buf: list[SemanticChunk] = []
    buf_len = 0

    for sc in semantic_chunks:
        tlen = len(sc.text)
        if buf and buf_len + tlen > parent_max:
            groups.append(buf)
            buf = [sc]
            buf_len = tlen
        else:
            buf.append(sc)
            buf_len += tlen
    if buf:
        groups.append(buf)

    parent_index = 0
    child_index = 0

    for group in groups:
        parent_id = new_chunk_id()
        content = "\n\n".join(c.text for c in group)
        first = group[0]
        parent = PremiumChunk(
            chunk_id=parent_id,
            parent_id=parent_id,
            document_id=document_id,
            document_name=document_name,
            section=first.section,
            subsection=first.subsection,
            title=first.title or f"Seção {parent_index + 1}",
            summary="",
            tags=[],
            keywords=[],
            content=content[:parent_max],
            content_type=first.content_type,
            semantic_context="",
            source_type=source_type,
            created_at=utc_now_iso(),
            embedding_model=embedding_model,
            language=language,
            version=1,
            level=ChunkLevel.PARENT,
            chunk_index=parent_index,
            extra={**extra},
        )
        parent.contextualized_content = build_contextual_text(
            parent.content,
            document_name=document_name,
            section=parent.section,
            subsection=parent.subsection,
            title=parent.title,
        )
        enrich_chunk_metadata(parent)
        parents.append(parent)
        parent_index += 1

        for sc in group:
            for part in _split_child_text(sc.text, child_min, child_max):
                child_id = new_chunk_id()
                child = PremiumChunk(
                    chunk_id=child_id,
                    parent_id=parent_id,
                    document_id=document_id,
                    document_name=document_name,
                    section=sc.section,
                    subsection=sc.subsection,
                    title=sc.title,
                    summary="",
                    tags=[],
                    keywords=[],
                    content=part,
                    content_type=sc.content_type,
                    semantic_context="",
                    source_type=source_type,
                    created_at=utc_now_iso(),
                    embedding_model=embedding_model,
                    language=language,
                    version=1,
                    level=ChunkLevel.CHILD,
                    chunk_index=child_index,
                    extra={**extra, "parent_content": parent.content[:8000]},
                )
                child.contextualized_content = build_contextual_text(
                    child.content,
                    document_name=document_name,
                    section=sc.section,
                    subsection=sc.subsection,
                    title=sc.title,
                )
                enrich_chunk_metadata(child)
                children.append(child)
                child_index += 1

        if len(content) < parent_min and len(group) > 1:
            continue

    if not children and semantic_chunks:
        sc = semantic_chunks[0]
        parent_id = new_chunk_id()
        parent = PremiumChunk(
            chunk_id=parent_id,
            parent_id=parent_id,
            document_id=document_id,
            document_name=document_name,
            section=sc.section,
            subsection=sc.subsection,
            title=sc.title,
            summary="",
            tags=[],
            keywords=[],
            content=sc.text,
            content_type=sc.content_type,
            semantic_context="",
            source_type=source_type,
            created_at=utc_now_iso(),
            embedding_model=embedding_model,
            language=language,
            version=1,
            level=ChunkLevel.PARENT,
            chunk_index=0,
            extra={**extra},
        )
        enrich_chunk_metadata(parent)
        parents.append(parent)
        child = PremiumChunk(
            chunk_id=new_chunk_id(),
            parent_id=parent_id,
            document_id=document_id,
            document_name=document_name,
            section=sc.section,
            subsection=sc.subsection,
            title=sc.title,
            summary="",
            tags=[],
            keywords=[],
            content=sc.text,
            content_type=sc.content_type,
            semantic_context="",
            source_type=source_type,
            created_at=utc_now_iso(),
            embedding_model=embedding_model,
            language=language,
            version=1,
            level=ChunkLevel.CHILD,
            chunk_index=0,
            extra={**extra, "parent_content": parent.content[:8000]},
        )
        child.contextualized_content = build_contextual_text(
            child.content,
            document_name=document_name,
            section=sc.section,
            subsection=sc.subsection,
            title=sc.title,
        )
        enrich_chunk_metadata(child)
        children.append(child)

    return parents, children


def _split_child_text(text: str, min_chars: int, max_chars: int) -> list[str]:
    t = (text or "").strip()
    if not t:
        return []
    if len(t) <= max_chars:
        return [t]

    paragraphs = [p.strip() for p in t.split("\n\n") if p.strip()]
    parts: list[str] = []
    buf: list[str] = []
    buf_len = 0

    for p in paragraphs:
        plen = len(p) + (2 if buf else 0)
        if buf_len + plen > max_chars and buf:
            parts.append("\n\n".join(buf))
            buf = [p]
            buf_len = len(p)
        else:
            buf.append(p)
            buf_len += plen

    if buf:
        joined = "\n\n".join(buf)
        if parts and len(joined) < min_chars:
            parts[-1] = parts[-1] + "\n\n" + joined
        else:
            parts.append(joined)

    return parts or [t[:max_chars]]
