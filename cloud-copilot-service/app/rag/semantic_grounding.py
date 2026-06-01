"""Semantic groundedness: sentence-level embedding attribution vs RAG chunks."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.embedding_cache import embed_query_cached
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)

_INSUFFICIENT_PT = (
    "não há informação",
    "nao ha informacao",
    "base de conhecimento",
    "contexto insuficiente",
    "nao encontrei",
    "não encontrei",
)


@dataclass
class SentenceAttribution:
    sentence: str
    supported: bool
    semantic_similarity: float
    supported_by_chunks: list[str] = field(default_factory=list)
    chunk_scores: dict[str, float] = field(default_factory=dict)


@dataclass
class SemanticGroundingResult:
    groundedness_score: float
    hallucination_risk: float
    supported_sentences: int
    unsupported_sentences: int
    unsupported_claims: list[str]
    attributions: list[SentenceAttribution] = field(default_factory=list)
    rag_usage_percent: float = 0.0
    prior_knowledge_percent: float = 0.0
    retrieval_quality: float = 0.0
    explanation_reasons: list[str] = field(default_factory=list)
    avg_semantic_similarity: float = 0.0
    latency_ms: int = 0


def split_sentences(text: str) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    out: list[str] = []
    for p in parts:
        s = re.sub(r"\s+", " ", p).strip()
        if len(s) >= 12:
            out.append(s)
    if not out and len(text) >= 12:
        out.append(text[:500])
    return out[:40]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na <= 0 or nb <= 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


async def _embed_batch(
    texts: list[str],
    *,
    api_key: str | None,
    settings: Settings,
) -> list[list[float] | None]:
    if not texts:
        return []
    tasks = [embed_query_cached(t[:8000], settings=settings, api_key=api_key) for t in texts]
    return await asyncio.gather(*tasks, return_exceptions=False)


def _grounding_cache_key(tenant_id: str, reply: str, chunk_ids: list[str]) -> str:
    h = hashlib.sha256()
    h.update(tenant_id.encode())
    h.update(reply[:2000].encode())
    h.update(",".join(sorted(chunk_ids)).encode())
    return h.hexdigest()[:32]


async def _cache_get(settings: Settings, key: str) -> dict | None:
    if not getattr(settings, "rag_grounding_cache_enabled", True):
        return None
    try:
        from app.cache.performance_cache import cache_get_json

        return await cache_get_json(f"copilot:grounding:{key}", settings=settings)
    except Exception:
        return None


async def _cache_set(settings: Settings, key: str, payload: dict) -> None:
    if not getattr(settings, "rag_grounding_cache_enabled", True):
        return
    try:
        from app.cache.performance_cache import cache_set

        ttl = int(getattr(settings, "rag_grounding_cache_ttl_seconds", 300))
        await cache_set(
            f"copilot:grounding:{key}",
            json.dumps(payload, default=str),
            ttl_seconds=ttl,
            settings=settings,
        )
    except Exception:
        pass


async def validate_response_semantically(
    reply: str,
    chunks: list,
    *,
    tenant_id: str = "",
    api_key: str | None = None,
    settings: Settings | None = None,
    support_threshold: float | None = None,
    requires_rag: bool = True,
) -> SemanticGroundingResult:
    """
    Compare each answer sentence to retrieved chunks via embeddings + cosine similarity.
    """
    s = settings or get_settings()
    full_threshold = support_threshold if support_threshold is not None else float(
        getattr(s, "rag_semantic_support_threshold", 0.58)
    )
    partial_threshold = float(getattr(s, "rag_semantic_partial_threshold", 0.42))
    risk_cap = float(getattr(s, "rag_grounding_hallucination_cap", 0.72))
    t0 = time.perf_counter()

    sentences = split_sentences(reply)
    lower_reply = reply.lower()
    if any(m in lower_reply for m in _INSUFFICIENT_PT):
        return SemanticGroundingResult(
            groundedness_score=1.0,
            hallucination_risk=0.0,
            supported_sentences=len(sentences) or 1,
            unsupported_sentences=0,
            unsupported_claims=[],
            rag_usage_percent=100.0,
            prior_knowledge_percent=0.0,
            retrieval_quality=1.0 if chunks else 0.5,
            explanation_reasons=["explicit_insufficient_context_acknowledgment"],
            avg_semantic_similarity=1.0,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    if not sentences:
        return SemanticGroundingResult(
            groundedness_score=0.0,
            hallucination_risk=1.0,
            supported_sentences=0,
            unsupported_sentences=0,
            unsupported_claims=["empty_response"],
            explanation_reasons=["empty_response"],
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    if not requires_rag:
        return SemanticGroundingResult(
            groundedness_score=0.75,
            hallucination_risk=0.12,
            supported_sentences=len(sentences) or 1,
            unsupported_sentences=0,
            unsupported_claims=[],
            rag_usage_percent=0.0,
            prior_knowledge_percent=100.0,
            retrieval_quality=0.5,
            explanation_reasons=["rag_not_required_for_intent"],
            avg_semantic_similarity=0.5,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    if requires_rag and not chunks:
        return SemanticGroundingResult(
            groundedness_score=0.0,
            hallucination_risk=0.9,
            supported_sentences=0,
            unsupported_sentences=len(sentences),
            unsupported_claims=sentences[:5],
            rag_usage_percent=0.0,
            prior_knowledge_percent=100.0,
            retrieval_quality=0.0,
            explanation_reasons=["rag_required_no_chunks"],
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    chunk_ids = [str(getattr(c, "id", i)) for i, c in enumerate(chunks)]
    cache_key = _grounding_cache_key(tenant_id, reply, chunk_ids)
    cached = await _cache_get(s, cache_key)
    if cached:
        metrics_registry.cache_ops.labels(layer="grounding", result="hit").inc()
        return SemanticGroundingResult(**cached)

    chunk_texts = [
        (str(getattr(c, "id", i)), (getattr(c, "text", "") or "")[:4000])
        for i, c in enumerate(chunks)
        if (getattr(c, "text", "") or "").strip()
    ]
    embed_inputs = list(sentences) + [t for _, t in chunk_texts]
    vectors = await _embed_batch(embed_inputs, api_key=api_key, settings=s)
    n_sent = len(sentences)
    sent_vecs = vectors[:n_sent]
    chunk_vecs = vectors[n_sent:]

    attributions: list[SentenceAttribution] = []
    unsupported_claims: list[str] = []
    sims_all: list[float] = []
    supported_weight = 0.0

    for i, sentence in enumerate(sentences):
        sv = sent_vecs[i]
        if not sv:
            attributions.append(
                SentenceAttribution(sentence=sentence, supported=False, semantic_similarity=0.0)
            )
            unsupported_claims.append(sentence)
            continue
        best_sim = 0.0
        best_ids: list[str] = []
        chunk_score_map: dict[str, float] = {}
        for j, (cid, _) in enumerate(chunk_texts):
            cv = chunk_vecs[j] if j < len(chunk_vecs) else None
            if not cv:
                continue
            sim = cosine_similarity(sv, cv)
            chunk_score_map[cid] = round(sim, 4)
            if sim > best_sim:
                best_sim = sim
                best_ids = [cid]
            elif sim >= full_threshold and cid not in best_ids:
                best_ids.append(cid)
        sims_all.append(best_sim)

        if best_sim >= full_threshold:
            supported = True
            weight = 1.0
        elif best_sim >= partial_threshold:
            supported = True
            weight = 0.65
        else:
            supported = False
            weight = 0.0
            unsupported_claims.append(sentence)

        supported_weight += weight
        attributions.append(
            SentenceAttribution(
                sentence=sentence,
                supported=supported,
                semantic_similarity=round(best_sim, 4),
                supported_by_chunks=best_ids[:5],
                chunk_scores=chunk_score_map,
            )
        )

    total = len(sentences)
    supported_n = sum(1 for a in attributions if a.supported)
    unsupported_n = len(unsupported_claims)
    avg_sim = sum(sims_all) / len(sims_all) if sims_all else 0.0
    max_sim = max(sims_all) if sims_all else 0.0
    chunk_retrieval_scores = [
        float(getattr(c, "score", 0)) for c in chunks if float(getattr(c, "score", 0)) > 0
    ]
    retrieval_quality = 0.0
    if chunk_retrieval_scores:
        retrieval_quality = round(
            min(1.0, (sum(chunk_retrieval_scores) / len(chunk_retrieval_scores)) * 0.5 + avg_sim * 0.5),
            3,
        )

    support_ratio = supported_weight / max(total, 1)
    groundedness_score = round(
        min(1.0, support_ratio * 0.45 + avg_sim * 0.35 + retrieval_quality * 0.20),
        3,
    )
    if max_sim >= partial_threshold:
        groundedness_score = round(min(1.0, max(groundedness_score, max_sim * 0.85)), 3)

    unsupported_ratio = 1.0 - support_ratio
    sim_penalty = max(0.0, (0.48 - avg_sim) * 0.70) if avg_sim > 0 else 0.22
    hallucination_risk = round(min(1.0, unsupported_ratio * 0.50 + sim_penalty), 3)
    if retrieval_quality >= 0.28 or avg_sim >= 0.36:
        hallucination_risk = round(min(hallucination_risk, risk_cap), 3)
    if max_sim >= full_threshold:
        hallucination_risk = round(min(hallucination_risk, risk_cap + 0.08), 3)

    rag_pct = round(100.0 * support_ratio, 1) if total else 0.0

    reasons: list[str] = []
    if avg_sim > 0:
        reasons.append(f"{int(avg_sim * 100)}% semantic similarity avg")
    if supported_n:
        reasons.append(f"{supported_n}/{total} sentences supported by RAG")
    partial_n = max(0, supported_n - sum(1 for a in attributions if a.semantic_similarity >= full_threshold))
    if partial_n:
        reasons.append(f"{partial_n} sentence(s) with partial RAG anchor (paraphrase)")
    if unsupported_n:
        reasons.append(f"{unsupported_n} unsupported sentence(s)")
    chunk_refs = sorted(
        {cid for a in attributions for cid in a.supported_by_chunks},
        key=lambda x: (len(x), x),
    )[:6]
    if chunk_refs:
        reasons.append(f"Supported by chunks: {', '.join(chunk_refs)}")

    result = SemanticGroundingResult(
        groundedness_score=groundedness_score,
        hallucination_risk=hallucination_risk,
        supported_sentences=supported_n,
        unsupported_sentences=unsupported_n,
        unsupported_claims=unsupported_claims[:10],
        attributions=attributions,
        rag_usage_percent=rag_pct,
        prior_knowledge_percent=round(100.0 - rag_pct, 1),
        retrieval_quality=retrieval_quality,
        explanation_reasons=reasons,
        avg_semantic_similarity=round(avg_sim, 4),
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )
    metrics_registry.cache_ops.labels(layer="grounding", result="miss").inc()
    await _cache_set(s, cache_key, {k: v for k, v in result.__dict__.items() if k != "attributions"})
    return result
