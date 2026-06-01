"""Structured chunk records for premium RAG ingestion."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4


class ChunkLevel(StrEnum):
    PARENT = "parent"
    CHILD = "child"


@dataclass(slots=True)
class PremiumChunk:
    chunk_id: str
    parent_id: str
    document_id: str
    document_name: str
    section: str
    subsection: str
    title: str
    summary: str
    tags: list[str]
    keywords: list[str]
    content: str
    content_type: str
    semantic_context: str
    source_type: str
    created_at: str
    embedding_model: str
    language: str
    version: int
    level: ChunkLevel
    chunk_index: int = 0
    contextualized_content: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_payload(self, *, tenant_id: str, collection: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "chunk_id": self.chunk_id,
            "parent_id": self.parent_id,
            "document_id": self.document_id,
            "document_name": self.document_name,
            "section": self.section,
            "subsection": self.subsection,
            "title": self.title,
            "summary": self.summary,
            "tags": self.tags,
            "keywords": self.keywords,
            "content": self.content,
            "content_type": self.content_type,
            "semantic_context": self.semantic_context,
            "source_type": self.source_type,
            "created_at": self.created_at,
            "embedding_model": self.embedding_model,
            "language": self.language,
            "version": self.version,
            "chunk_level": self.level.value,
            "chunk_index": self.chunk_index,
            "tenant_id": tenant_id,
            "text": self.contextualized_content or self.content,
        }
        if collection:
            payload["collection"] = collection
        payload.update(self.extra)
        if self.level == ChunkLevel.CHILD and self.extra.get("parent_content"):
            payload["parent_content"] = self.extra["parent_content"]
        return payload

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "parent_id": self.parent_id,
            "document_id": self.document_id,
            "document_name": self.document_name,
            "section": self.section,
            "subsection": self.subsection,
            "title": self.title,
            "summary": self.summary,
            "tags": self.tags,
            "keywords": self.keywords,
            "content": self.content,
            "content_type": self.content_type,
            "semantic_context": self.semantic_context,
            "source_type": self.source_type,
            "created_at": self.created_at,
            "embedding_model": self.embedding_model,
            "language": self.language,
            "version": self.version,
            "level": self.level.value,
            "chunk_index": self.chunk_index,
            "contextualized_content": self.contextualized_content,
        }


@dataclass(slots=True)
class PremiumIngestionResult:
    parents: list[PremiumChunk]
    children: list[PremiumChunk]
    metrics: dict[str, Any] = field(default_factory=dict)
    chunk_preview: list[dict[str, Any]] = field(default_factory=list)


def new_chunk_id() -> str:
    return str(uuid4())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
