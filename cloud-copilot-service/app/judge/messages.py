"""User-facing messages when Judge Layer blocks a response."""

from __future__ import annotations

from app.judge.schemas import JudgeAggregateResult


def judge_blocked_message(result: JudgeAggregateResult) -> str:
    """Mensagem amigável — sem expor Judge Layer nem detalhes de governança."""
    _ = result
    return (
        "Não encontrei informação suficiente na base de conhecimento para responder "
        "com segurança a esta pergunta. Reformule o pedido, seja mais específico ou "
        "indique o contexto (cliente, produto ou ambiente) para eu buscar melhor."
    )
