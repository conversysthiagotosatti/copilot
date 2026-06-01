"""Groundedness Judge — semantic embedding validation vs RAG chunks."""

from __future__ import annotations

import asyncio

from app.config.settings import Settings, get_settings
from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import GroundednessVerdict, SentenceAttributionRow
from app.rag.semantic_grounding import validate_response_semantically
from app.security.hallucination import HallucinationGuard
from app.schemas.rag_retrieval import RAGChunk


class GroundednessJudge:
    name = "groundedness"

    def __init__(self) -> None:
        self._guard = HallucinationGuard()

    async def evaluate_async(self, ctx: JudgeEvaluationContext) -> GroundednessVerdict:
        settings = get_settings()
        api_key = (ctx.metadata or {}).get("openai_api_key")
        chunks = [
            RAGChunk(id=c.id, text=c.text, score=c.score, metadata=c.metadata)
            for c in ctx.retrieved_chunks
        ]
        suff = self._guard.evaluate(chunks) if ctx.requires_rag else None

        if not ctx.llm_response.strip():
            return GroundednessVerdict(
                groundedness_score=0.0,
                hallucination_risk=1.0,
                unsupported_claims=["empty_response"],
                approved=False,
                reasons=["empty_response"],
                explainable_reasons=["Resposta vazia — bloqueado"],
            )

        if not getattr(settings, "rag_semantic_grounding_enabled", True):
            return self._heuristic_fallback(ctx, chunks, suff)

        sem = await validate_response_semantically(
            ctx.llm_response,
            ctx.retrieved_chunks,
            tenant_id=ctx.tenant_id,
            api_key=str(api_key) if api_key else None,
            settings=settings,
            requires_rag=ctx.requires_rag,
        )

        reasons = list(sem.explanation_reasons)
        if suff and not suff.sufficient:
            reasons.append(f"rag_gate:{suff.reason}")

        max_unsupported = int(getattr(settings, "rag_max_unsupported_sentences", 4))
        approved = (
            sem.hallucination_risk
            < float(getattr(settings, "judge_hallucination_maximum", 0.68))
            and sem.groundedness_score
            >= float(getattr(settings, "judge_groundedness_minimum", 0.42))
            and sem.unsupported_sentences <= max_unsupported
        )
        if ctx.requires_rag and not chunks and sem.hallucination_risk > 0.5:
            approved = False

        attributions = [
            SentenceAttributionRow(
                sentence=a.sentence,
                supported=a.supported,
                semantic_similarity=a.semantic_similarity,
                supported_by_chunks=a.supported_by_chunks,
            )
            for a in sem.attributions[:20]
        ]

        explainable = list(sem.explanation_reasons)
        if approved:
            explainable.insert(0, "Aprovado: resposta semanticamente ancorada no RAG")
        else:
            explainable.insert(0, "Bloqueado: claims sem suporte semântico no contexto recuperado")

        return GroundednessVerdict(
            groundedness_score=sem.groundedness_score,
            hallucination_risk=sem.hallucination_risk,
            context_adherence=sem.avg_semantic_similarity,
            unsupported_claims=sem.unsupported_claims,
            chunk_relevance_scores=[c.score for c in ctx.retrieved_chunks if c.score > 0][:16],
            supported_sentences=sem.supported_sentences,
            unsupported_sentences=sem.unsupported_sentences,
            rag_usage_percent=sem.rag_usage_percent,
            prior_knowledge_percent=sem.prior_knowledge_percent,
            retrieval_quality=sem.retrieval_quality,
            sentence_attributions=attributions,
            approved=approved,
            confidence=0.92 if sem.avg_semantic_similarity > 0.75 else 0.78,
            reasons=reasons,
            explainable_reasons=explainable,
        )

    def _heuristic_fallback(self, ctx, chunks, suff) -> GroundednessVerdict:
        chunk_scores = [c.score for c in ctx.retrieved_chunks if c.score > 0]
        avg_sim = sum(chunk_scores) / len(chunk_scores) if chunk_scores else 0.0
        hallucination_risk = 0.35 if ctx.requires_rag and not chunks else 0.1
        if suff and not suff.sufficient:
            hallucination_risk = max(hallucination_risk, 0.55)
        return GroundednessVerdict(
            groundedness_score=round(max(0.0, 1.0 - hallucination_risk), 3),
            hallucination_risk=round(hallucination_risk, 3),
            context_adherence=round(avg_sim, 3),
            approved=hallucination_risk < 0.35,
            reasons=["semantic_grounding_disabled"],
            explainable_reasons=["Validação semântica desabilitada — heurística de retrieval"],
        )

    def evaluate(self, ctx: JudgeEvaluationContext) -> GroundednessVerdict:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.evaluate_async(ctx))
        raise RuntimeError("Use evaluate_async inside async context")
