"""Contexto do copilot a partir do Postgres local (sem chamar APIs externas)."""

from __future__ import annotations

from typing import Any

from clientes.models import Cliente
from cloud_marketplace_copilot.services.openai_key import mask_parametro_valor_for_llm_context
from parametro.models import ParametroCliente


def build_local_context_snapshot(cliente_id: int, module: str) -> dict[str, Any]:
    ctx: dict[str, Any] = {
        "cliente_id": cliente_id,
        "module": module,
        "source": "local_db",
    }
    errors: list[str] = []

    try:
        cliente = Cliente.objects.get(pk=cliente_id)
        ctx["cliente"] = {
            "id": cliente.id,
            "nome": cliente.nome,
            "ativo": cliente.ativo,
            "documento": cliente.documento,
        }
    except Cliente.DoesNotExist:
        errors.append(f"cliente {cliente_id} nao encontrado no banco local")
        ctx["context_errors"] = errors
        return ctx

    params_raw = list(
        ParametroCliente.objects.filter(cliente_id=cliente_id).values("nome", "valor", "descricao")[:80]
    )
    ctx["parametros_cliente"] = [
        {
            **p,
            "valor": mask_parametro_valor_for_llm_context(str(p.get("nome") or ""), p.get("valor")),
        }
        for p in params_raw
    ]

    if module in ("cloud", "both"):
        ctx["vms"] = []
        ctx["cloud_local"] = (
            "Dados de inventário: use conexão conversys_apps (tabelas cloud) ou API Conversys com JWT."
        )

    if module in ("marketplace", "both"):
        ctx["marketplace_local"] = (
            "Dados marketplace: use conexão conversys_apps (SaldoCliente, cesta) ou API Conversys com JWT."
        )
        for p in params_raw:
            nome = (p.get("nome") or "").lower()
            if "saldo" in nome or "credito" in nome or "marketplace" in nome:
                ctx.setdefault("marketplace_hints", []).append(p)

    if errors:
        ctx["context_errors"] = errors
    return ctx
