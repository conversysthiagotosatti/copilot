"""Self-reflection — confidence and reasoning chain."""

from __future__ import annotations

from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import SelfReflectionVerdict


class SelfReflectionJudge:
    name = "reflection"

    def evaluate(self, ctx: JudgeEvaluationContext) -> SelfReflectionVerdict:
        reply = ctx.llm_response or ""
        hedge = sum(1 for w in ("talvez", "possivelmente", "pode ser", "might", "perhaps") if w in reply.lower())
        assertive = sum(1 for w in ("certamente", "definitivamente", "sempre", "guaranteed") if w in reply.lower())

        confidence = 0.82
        if hedge > 2:
            confidence += 0.05
        if assertive > 1 and ctx.requires_rag and not ctx.retrieved_chunks:
            confidence -= 0.25

        reasoning_valid = "step" not in reply.lower() or "1." in reply or "primeiro" in reply.lower()
        chain_valid = len(reply) < 12_000

        critique_parts: list[str] = []
        if not ctx.retrieved_chunks and ctx.requires_rag:
            critique_parts.append("RAG exigido sem contexto recuperado.")
        if len(reply) < 40:
            critique_parts.append("Resposta muito curta.")

        return SelfReflectionVerdict(
            confidence=round(max(0.0, min(1.0, confidence)), 3),
            critique=" ".join(critique_parts) or "ok",
            reasoning_valid=reasoning_valid,
            chain_valid=chain_valid,
        )
