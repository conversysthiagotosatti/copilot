"""Hierarchical retrieval: search child chunks, expand with parent context."""

from __future__ import annotations

from typing import Any

from app.config.settings import Settings, get_settings
from app.schemas.rag import RAGChunk
from qdrant_client.http import models as qm


def premium_retrieval_filter(
    base_filter: qm.Filter,
    *,
    child_only: bool = True,
) -> qm.Filter:
    """Restrict vector search to child chunks when premium indexing is active."""
    if not child_only:
        return base_filter
    must = list(base_filter.must or [])
    must.append(
        qm.FieldCondition(
            key="metadata.chunk_level",
            match=qm.MatchValue(value="child"),
        )
    )
    return qm.Filter(must=must)


def attach_parent_context(
    chunks: list[RAGChunk],
    settings: Settings | None = None,
    *,
    max_parent_chars: int = 4000,
) -> list[RAGChunk]:
    """
    Inject parent document context into retrieved child chunks for LLM grounding.
    """
    s = settings or get_settings()
    if not getattr(s, "rag_premium_hierarchical_retrieval", True):
        return chunks

    out: list[RAGChunk] = []
    for c in chunks:
        meta = dict(c.metadata or {})
        parent_content = (
            meta.get("parent_content")
            or meta.get("metadata", {}).get("parent_content")
            if isinstance(meta.get("metadata"), dict)
            else None
        )
        if not parent_content:
            parent_content = meta.get("parent_content")

        section = meta.get("section") or meta.get("metadata", {}).get("section", "")
        doc_name = meta.get("document_name") or meta.get("document_id") or ""
        breadcrumb = doc_name
        if section:
            breadcrumb = f"{doc_name} > {section}"

        if parent_content:
            grounded = (
                f"[Contexto do documento: {breadcrumb}]\n"
                f"{str(parent_content)[:max_parent_chars]}\n\n"
                f"[Trecho relevante]\n{c.text}"
            )
        else:
            grounded = c.text

        new_meta = {**meta, "hierarchical_grounding": bool(parent_content)}
        out.append(
            RAGChunk(
                id=c.id,
                score=c.score,
                text=grounded,
                metadata=new_meta,
            )
        )
    return out
