"""Response Quality Judge — heuristic + structure."""

from __future__ import annotations

from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import QualityVerdict


class QualityJudge:
    name = "quality"

    def evaluate(self, ctx: JudgeEvaluationContext) -> QualityVerdict:
        reply = (ctx.llm_response or "").strip()
        prompt = (ctx.user_prompt or "").strip()

        if not reply:
            return QualityVerdict(
                quality_score=0.0, clarity=0.0, relevance=0.0, completeness=0.0, operational_usefulness=0.0
            )

        clarity = 0.85
        if len(reply) > 4000:
            clarity -= 0.15
        if reply.count("\n\n\n") > 2:
            clarity -= 0.1

        relevance = 0.8
        prompt_tokens = set(w.lower() for w in prompt.split() if len(w) > 4)
        reply_tokens = set(w.lower() for w in reply.split() if len(w) > 4)
        if prompt_tokens:
            overlap = len(prompt_tokens & reply_tokens) / max(len(prompt_tokens), 1)
            relevance = min(1.0, 0.55 + overlap * 0.45)

        completeness = 0.75
        if len(reply) < 30 and len(prompt) > 80:
            completeness = 0.35
        elif len(reply) >= min(80, len(prompt) // 2):
            completeness = 0.9

        operational = 0.8
        if any(k in reply.lower() for k in ("passo", "recomendo", "ação", "verificar", "deploy", "crédito", "vm")):
            operational += 0.1
        operational = min(1.0, operational)

        quality = (clarity + relevance + completeness + operational) / 4.0

        return QualityVerdict(
            quality_score=round(quality, 3),
            clarity=round(clarity, 3),
            relevance=round(relevance, 3),
            completeness=round(completeness, 3),
            operational_usefulness=round(operational, 3),
        )
