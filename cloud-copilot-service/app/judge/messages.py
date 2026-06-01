"""User-facing messages when Judge Layer blocks a response."""

from __future__ import annotations

from app.judge.schemas import JudgeAggregateResult


def judge_blocked_message(result: JudgeAggregateResult) -> str:
    reasons = result.decision.block_reasons or ["policy_violation"]
    explain = result.decision.explainable_summary or result.groundedness.explainable_reasons
    joined = "; ".join(reasons[:5])
    explain_txt = ""
    if explain:
        explain_txt = " Explicação: " + "; ".join(explain[:4]) + "."
    unsupported = result.groundedness.unsupported_claims[:2]
    uns_txt = ""
    if unsupported:
        uns_txt = " Claims sem suporte: " + " | ".join(unsupported) + "."
    return (
        "A resposta foi bloqueada pela governança RAG (Judge Layer). "
        f"Motivos: {joined}.{explain_txt}{uns_txt} "
        "A resposta deve usar apenas o contexto recuperado. Reformule ou peça mais documentação."
    )
