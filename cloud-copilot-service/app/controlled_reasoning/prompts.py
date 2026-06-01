"""Dual-mode prompt instructions for controlled architectural reasoning."""

from __future__ import annotations

from app.controlled_reasoning.policies import get_policy
from app.controlled_reasoning.types import ResponseType

_CONTROLLED_SUFFIX = """
CONTROLLED ENTERPRISE REASONING (obrigatório quando aplicável):
1. Comece com o que está na documentação recuperada: "Baseado na documentação recuperada..."
2. Separe recomendações: "Como recomendação arquitetural..."
3. Declare suposições: "Assumindo workload enterprise..."
4. NUNCA invente métricas exatas, versões instaladas no ambiente do cliente, ou produtos inexistentes.
5. NUNCA afirme fatos específicos do ambiente do usuário sem grounding.
6. Use linguagem de inferência aceitável: normalmente, tipicamente, recomenda-se.
"""


def reasoning_system_suffix(response_type: ResponseType | str) -> str:
    policy = get_policy(str(response_type))
    if not policy.allow_reasoning:
        return (
            "\nMODO FACTUAL: responda apenas com base no contexto recuperado. "
            "Se insuficiente, diga o que falta.\n"
        )
    return _CONTROLLED_SUFFIX


def build_controlled_regeneration_user_message(
    original_user: str,
    rag_context: str,
    *,
    response_type: str = "architecture",
) -> str:
    return (
        "REGENERAÇÃO (Controlled Enterprise Reasoning):\n"
        "Reestruture a resposta com:\n"
        "1) Contexto recuperado (citar apenas o que está no RAG)\n"
        "2) Reasoning arquitetural claramente rotulado\n"
        "3) Assumptions explícitas\n"
        "4) Confidence level implícito no texto\n"
        f"Tipo de resposta: {response_type}\n\n"
        f"RAG_CONTEXT:\n{rag_context.strip()}\n\n"
        f"USER:\n{original_user.strip()}"
    )
