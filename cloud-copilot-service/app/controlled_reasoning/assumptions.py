"""Assumption tagging, confidence labels, response footer."""

from __future__ import annotations

from app.controlled_reasoning.hybrid_governance import confidence_label
from app.controlled_reasoning.hallucination_tiers import classify_hallucination_tier
from app.controlled_reasoning.types import ConfidenceLabel


def build_reasoning_footer(
    *,
    response_type: str,
    confidence: ConfidenceLabel,
    has_rag: bool,
) -> str:
    if response_type == "factual":
        return ""
    lines = [
        "",
        "---",
        "**Governança de resposta (Controlled Enterprise Reasoning)**",
    ]
    if has_rag:
        lines.append("- Documentação recuperada (RAG)")
    if response_type in ("architecture", "sizing", "recommendation", "best_practice"):
        lines.append("- Reasoning arquitetural controlado")
        lines.append("- Práticas comuns de mercado (sem fingir grounding absoluto)")
    lines.append(f"- Nível de confiança: `{confidence}`")
    return "\n".join(lines)


def append_controlled_footer(
    reply: str,
    *,
    response_type: str,
    groundedness: float = 0.0,
    has_rag: bool = False,
) -> str:
    if not (reply or "").strip():
        return reply
    if "Controlled Enterprise Reasoning" in reply:
        return reply
    tier = classify_hallucination_tier(reply, response_type=response_type)
    label = confidence_label(
        groundedness=groundedness,
        response_type=response_type,
        has_chunks=has_rag,
        tier=tier,
    )
    footer = build_reasoning_footer(
        response_type=response_type,
        confidence=label,
        has_rag=has_rag,
    )
    if not footer:
        return reply
    return f"{reply.rstrip()}\n{footer}"
