"""Textos de contexto cadastrados no copilot (Postgres local) injetados no prompt do LLM."""

from __future__ import annotations

from typing import Any

from django.db.models import Q

from cloud_marketplace_copilot.models import CopilotContextoTexto, CopilotModule


def merge_copilot_contexto_textos_into_context(
    context: dict[str, Any],
    cliente_id: int,
    module: str,
) -> dict[str, Any]:
    """Anexa textos ativos (globais ou do cliente) conforme o modulo da sessao."""
    mod: str = module if module in {c.value for c in CopilotModule} else CopilotModule.BOTH
    if mod == CopilotModule.BOTH:
        qmod = Q(modulo__in=[CopilotModule.CLOUD, CopilotModule.MARKETPLACE, CopilotModule.BOTH])
    else:
        qmod = Q(modulo=mod) | Q(modulo=CopilotModule.BOTH)
    base = CopilotContextoTexto.objects.filter(ativo=True).filter(qmod)

    globais = list(
        base.filter(cliente_id__isnull=True).order_by("ordem", "id")[:25]
    )
    por_cliente = list(
        base.filter(cliente_id=cliente_id).order_by("ordem", "id")[:25]
    )

    itens: list[dict[str, Any]] = []
    seen: set[int] = set()
    for row in globais + por_cliente:
        if row.pk in seen:
            continue
        seen.add(row.pk)
        itens.append(
            {
                "id": row.pk,
                "chave": row.chave or "",
                "titulo": row.titulo,
                "modulo": row.modulo,
                "escopo": "global" if row.cliente_id is None else "cliente",
                "conteudo": row.conteudo,
            }
        )

    return {**context, "copilot_contexto_textos": itens}
