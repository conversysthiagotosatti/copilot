"""
Semantic chunking: split on low cosine similarity between consecutive paragraphs.
No fixed chunk_size / overlap.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Sequence

from app.rag.parsers.structure import DocumentSection

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SemanticChunk:
    text: str
    paragraph_count: int
    section: str
    subsection: str
    title: str
    content_type: str
    coherence_score: float = 1.0


@dataclass(slots=True)
class SemanticChunkingMetrics:
    paragraphs: int = 0
    semantic_chunks: int = 0
    splits_on_similarity: int = 0
    merges: int = 0
    avg_coherence: float = 0.0


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


@dataclass
class SemanticChunkingEngine:
    """
    Sliding semantic window: embed paragraphs, split when similarity < threshold.
    Dynamic expansion merges tiny chunks; oversized chunks split at weakest boundary.
    """

    similarity_threshold: float = 0.82
    min_chunk_chars: int = 200
    max_chunk_chars: int = 4500
    embed_fn: object | None = None

    metrics: SemanticChunkingMetrics = field(default_factory=SemanticChunkingMetrics)

    def _embed_paragraphs(self, paragraphs: list[str]) -> list[list[float]]:
        if not paragraphs:
            return []
        if self.embed_fn is not None:
            try:
                vecs = self.embed_fn(paragraphs)
                if vecs and len(vecs) == len(paragraphs):
                    return [list(v) for v in vecs]
            except Exception as exc:
                logger.warning("semantic_chunk_embed_failed: %s", exc)
        return self._fallback_vectors(paragraphs)

    @staticmethod
    def _fallback_vectors(paragraphs: list[str]) -> list[list[float]]:
        """Deterministic bag-of-words vectors when API embeddings unavailable."""
        vocab: dict[str, int] = {}
        for p in paragraphs:
            for w in (p or "").lower().split():
                if len(w) > 2:
                    vocab.setdefault(w, len(vocab))
        dim = max(len(vocab), 32)
        out: list[list[float]] = []
        for p in paragraphs:
            vec = [0.0] * dim
            for w in (p or "").lower().split():
                idx = vocab.get(w)
                if idx is not None and idx < dim:
                    vec[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            out.append([x / norm for x in vec])
        return out

    def chunk_section(self, section: DocumentSection) -> list[SemanticChunk]:
        paras = section.paragraphs
        if not paras:
            return []
        if len(paras) == 1:
            return [
                SemanticChunk(
                    text=paras[0],
                    paragraph_count=1,
                    section=section.section,
                    subsection=section.subsection,
                    title=section.title,
                    content_type=section.content_type,
                )
            ]

        self.metrics.paragraphs += len(paras)
        vectors = self._embed_paragraphs(paras)
        boundaries = [0]
        splits = 0
        coherences: list[float] = []

        for i in range(1, len(paras)):
            sim = _cosine(vectors[i - 1], vectors[i])
            coherences.append(sim)
            if sim < self.similarity_threshold:
                boundaries.append(i)
                splits += 1

        self.metrics.splits_on_similarity += splits
        raw_groups: list[list[str]] = []
        for b_start, b_end in zip(boundaries, boundaries[1:] + [len(paras)]):
            raw_groups.append(paras[b_start:b_end])

        merged = self._merge_small(raw_groups)
        final = self._split_large(merged, vectors, paras)
        self.metrics.semantic_chunks += len(final)
        if coherences:
            self.metrics.avg_coherence = sum(coherences) / len(coherences)

        chunks: list[SemanticChunk] = []
        for group in final:
            text = "\n\n".join(group)
            chunks.append(
                SemanticChunk(
                    text=text,
                    paragraph_count=len(group),
                    section=section.section,
                    subsection=section.subsection,
                    title=section.title,
                    content_type=section.content_type,
                    coherence_score=self.metrics.avg_coherence,
                )
            )
        return chunks

    def chunk_document(self, sections: list[DocumentSection]) -> list[SemanticChunk]:
        out: list[SemanticChunk] = []
        for sec in sections:
            out.extend(self.chunk_section(sec))
        return out

    def _merge_small(self, groups: list[list[str]]) -> list[list[str]]:
        if not groups:
            return []
        merged: list[list[str]] = []
        buf: list[str] = []
        for g in groups:
            buf.extend(g)
            if len("\n\n".join(buf)) >= self.min_chunk_chars:
                merged.append(buf)
                buf = []
        if buf:
            if merged:
                merged[-1].extend(buf)
                self.metrics.merges += 1
            else:
                merged.append(buf)
        return merged

    def _split_large(
        self,
        groups: list[list[str]],
        vectors: list[list[float]],
        all_paras: list[str],
    ) -> list[list[str]]:
        result: list[list[str]] = []
        para_to_idx = {id(p): i for i, p in enumerate(all_paras)}

        for group in groups:
            text = "\n\n".join(group)
            if len(text) <= self.max_chunk_chars:
                result.append(group)
                continue
            if len(group) <= 1:
                result.append(group)
                continue
            weakest_i = 0
            weakest_sim = 2.0
            for i in range(1, len(group)):
                a_idx = para_to_idx.get(id(group[i - 1]), 0)
                b_idx = para_to_idx.get(id(group[i]), 0)
                if a_idx < len(vectors) and b_idx < len(vectors):
                    sim = _cosine(vectors[a_idx], vectors[b_idx])
                    if sim < weakest_sim:
                        weakest_sim = sim
                        weakest_i = i
            result.append(group[:weakest_i])
            result.append(group[weakest_i:])
        return result
