"""Low-confidence response when retrieval is insufficient."""

from __future__ import annotations

from app.config.settings import Settings, get_settings
from app.schemas.rag import RAGChunk
from app.security.hallucination import HallucinationGuard


def should_use_low_confidence_response(
    chunks: list[RAGChunk],
    *,
    requires_rag: bool,
    retrieval_quality: float | None = None,
    settings: Settings | None = None,
    query: str = "",
    response_type: str | None = None,
) -> bool:
    s = settings or get_settings()
    if not requires_rag:
        return False
    if not getattr(s, "runtime_low_confidence_mode_enabled", True):
        return False
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return False

    if getattr(s, "controlled_reasoning_enabled", True):
        from app.controlled_reasoning.classifier import classify_response_type
        from app.controlled_reasoning.policies import get_policy

        rt = response_type or classify_response_type(query)
        policy = get_policy(rt)
        if policy.allow_reasoning and chunks:
            best = max((c.score for c in chunks), default=0.0)
            if best >= float(getattr(s, "rag_min_score", 0.35)) * 0.85:
                return False

    suff = HallucinationGuard(s).evaluate(chunks)
    if not suff.sufficient:
        return True
    if retrieval_quality is not None and retrieval_quality < float(
        getattr(s, "runtime_min_retrieval_quality", 0.5)
    ):
        return True
    return False


LOW_CONFIDENCE_PT_BR = (
    "Não há contexto técnico suficiente para responder com segurança. "
    "Refine a pergunta ou consulte a documentação oficial do produto."
)


def low_confidence_message() -> str:
    return LOW_CONFIDENCE_PT_BR
