"""Agregação de dados para dashboard Marketplace: FinOps, contratos e relatórios."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Count, Sum
from django.utils import timezone as dj_tz

from clientes.models import Cliente
from cloud_marketplace_copilot.models import CopilotMessage, CopilotSession, CopilotTrace
from cloud_marketplace_copilot.services.conversys_monolith_context import fetch_conversys_monolith_snapshot


def _f(v: Any) -> float:
    if v is None:
        return 0.0
    if isinstance(v, Decimal):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _sum_movimentos(movs: list[dict], tipo: str | None = None) -> float:
    total = 0.0
    for m in movs:
        if tipo and (m.get("tipo") or "").lower() != tipo.lower():
            continue
        total += _f(m.get("valor"))
    return total


def _cesta_ativos(cesta: list[dict]) -> list[dict]:
    return [c for c in cesta if c.get("ativo") in (True, "true", "t", 1, "1")]


def _group_cesta_by_grupo(cesta: list[dict]) -> list[dict]:
    buckets: dict[str, list[dict]] = defaultdict(list)
    for item in cesta:
        g = item.get("grupo_nome") or "Outros"
        buckets[g].append(item)
    return [
        {"grupo": g, "count": len(items), "produtos": [i.get("produto") for i in items[:8]]}
        for g, items in sorted(buckets.items(), key=lambda x: -len(x[1]))
    ]


def _llm_costs_for_cliente(cliente_id: int, since: datetime | None) -> dict[str, Any]:
    qs = CopilotMessage.objects.filter(
        session__cliente_id=cliente_id,
        role=CopilotMessage.Role.ASSISTANT,
    ).select_related("session")
    if since:
        qs = qs.filter(consulted_at__gte=since)
    agg = qs.aggregate(
        total_usd=Sum("estimated_cost_usd"),
        messages=Count("id"),
        tokens_in=Sum("prompt_tokens"),
        tokens_out=Sum("completion_tokens"),
    )
    by_model: dict[str, float] = defaultdict(float)
    for row in (
        qs.exclude(llm_model="")
        .values("llm_model")
        .annotate(cost=Sum("estimated_cost_usd"), n=Count("id"))
    ):
        by_model[row["llm_model"] or "unknown"] = _f(row["cost"])
    return {
        "total_usd": _f(agg["total_usd"]),
        "messages": int(agg["messages"] or 0),
        "tokens_in": int(agg["tokens_in"] or 0),
        "tokens_out": int(agg["tokens_out"] or 0),
        "by_model": [{"model": k, "cost_usd": round(v, 4)} for k, v in sorted(by_model.items(), key=lambda x: -x[1])],
    }


def build_marketplace_dashboard(
    cliente_id: int,
    *,
    days: int = 30,
) -> dict[str, Any]:
    """Payload completo para UI e API."""
    now = dj_tz.now()
    since = now - timedelta(days=max(1, days))
    period_label = f"Últimos {days} dias"

    try:
        cliente = Cliente.objects.get(pk=cliente_id)
        cliente_nome = cliente.nome
    except Cliente.DoesNotExist:
        cliente_nome = f"Cliente {cliente_id}"

    mono = fetch_conversys_monolith_snapshot(cliente_id, "both")
    saldo = mono.get("conversys_marketplace_saldo") or mono.get("marketplace_saldo")
    cesta = list(mono.get("conversys_marketplace_cesta") or mono.get("marketplace_cesta") or [])
    movs = (
        (mono.get("marketplace_tables") or {}).get("MovimentacaoFinanceiraCliente")
        or []
    )
    grupos = (mono.get("marketplace_tables") or {}).get("GrupoCatalogoServicos") or []
    catalogo = (mono.get("marketplace_tables") or {}).get("CatalogoProdutos") or []
    precos = (mono.get("marketplace_tables") or {}).get("PrecoCatalogoProduto") or []
    invoices = (mono.get("cloud_tables") or {}).get("cloud_invoice") or []
    vmusage = (mono.get("cloud_tables") or {}).get("cloud_vmusage") or []
    pricing = (mono.get("cloud_tables") or {}).get("cloud_cloudpricingconfig")

    cesta_ativa = _cesta_ativos(cesta)
    credito = _f(saldo.get("credito_disponivel")) if saldo else 0.0
    cloud_spend = sum(_f(i.get("total")) for i in invoices)
    vm_cost_period = sum(_f(u.get("cost")) for u in vmusage)
    llm = _llm_costs_for_cliente(cliente_id, since)
    traces_n = CopilotTrace.objects.filter(cliente_id=cliente_id, created_at__gte=since).count()
    sessions_n = CopilotSession.objects.filter(cliente_id=cliente_id, updated_at__gte=since).count()

    debitos = _sum_movimentos(movs, "debito")
    creditos_mov = _sum_movimentos(movs, "credito")

    finops = {
        "credito_disponivel": credito,
        "movimentacoes_debito": debitos,
        "movimentacoes_credito": creditos_mov,
        "cloud_faturas_total": cloud_spend,
        "cloud_vmusage_periodo": vm_cost_period,
        "llm_custo_usd": llm["total_usd"],
        "llm_tokens_in": llm["tokens_in"],
        "llm_tokens_out": llm["tokens_out"],
        "pricing_config": pricing,
        "recent_invoices": invoices[:8],
        "recent_movimentacoes": movs[:12],
        "llm_by_model": llm["by_model"],
    }

    produtos_contratados = {
        "total_itens": len(cesta),
        "ativos": len(cesta_ativa),
        "por_grupo": _group_cesta_by_grupo(cesta_ativa),
        "itens": cesta_ativa[:40],
        "catalogo_ativos": len(catalogo),
        "grupos_catalogo": len(grupos),
        "tabela_precos": len(precos),
    }

    health_score = min(
        1.0,
        0.4
        + (0.2 if credito > 0 else 0)
        + (0.2 if len(cesta_ativa) > 0 else 0)
        + (0.2 if mono.get("conversys_apps_configured") else 0),
    )

    executive = {
        "title": "Relatório Executivo — Marketplace",
        "summary": (
            f"{cliente_nome}: crédito disponível {credito:,.2f}, "
            f"{len(cesta_ativa)} produto(s) contratado(s) ativo(s), "
            f"custo cloud acumulado (faturas) {cloud_spend:,.2f}, "
            f"custo LLM no período USD {llm['total_usd']:.4f}. "
            f"Score de saúde do tenant: {health_score * 100:.0f}%."
        ),
        "kpis": {
            "credito_disponivel": credito,
            "produtos_contratados_ativos": len(cesta_ativa),
            "cloud_spend_faturas": cloud_spend,
            "llm_cost_usd": llm["total_usd"],
            "health_score": round(health_score, 3),
        },
        "recommendations": _executive_recommendations(credito, cesta_ativa, llm["total_usd"]),
    }

    managerial = {
        "title": "Relatório Gerencial — Marketplace",
        "summary": (
            f"Análise gerencial para {cliente_nome} ({period_label}): "
            f"débitos {debitos:,.2f}, créditos em movimentação {creditos_mov:,.2f}, "
            f"{sessions_n} sessões copilot, {traces_n} traces."
        ),
        "por_grupo": produtos_contratados["por_grupo"],
        "finops_resumo": {
            "debito": debitos,
            "credito_mov": creditos_mov,
            "vm_cost": vm_cost_period,
        },
        "llm_by_model": llm["by_model"],
        "top_movimentacoes": movs[:10],
    }

    operational = {
        "title": "Relatório Operacional — Marketplace",
        "summary": (
            f"Detalhe operacional: {len(cesta)} itens na cesta, "
            f"{len(movs)} movimentações recentes, "
            f"{llm['messages']} respostas LLM com custo registrado."
        ),
        "cesta_detalhe": cesta[:30],
        "movimentacoes": movs[:25],
        "vmusage": vmusage[:15],
        "llm_detail": llm,
        "mono_errors": mono.get("conversys_db_errors") or [],
    }

    return {
        "cliente_id": cliente_id,
        "cliente_nome": cliente_nome,
        "period_label": period_label,
        "days": days,
        "generated_at": now.isoformat(),
        "conversys_apps_configured": bool(mono.get("conversys_apps_configured")),
        "finops": finops,
        "produtos_contratados": produtos_contratados,
        "reports": {
            "executive": executive,
            "managerial": managerial,
            "operational": operational,
        },
    }


def _executive_recommendations(credito: float, cesta: list, llm_cost: float) -> list[str]:
    recs: list[str] = []
    if credito < 1000:
        recs.append("Avaliar recarga de créditos — saldo abaixo do patamar recomendado.")
    if not cesta:
        recs.append("Nenhum produto ativo na cesta — revisar contratações no catálogo.")
    if llm_cost > 50:
        recs.append("Custo LLM elevado — otimizar prompts e usar modelos econômicos.")
    if not recs:
        recs.append("Manter monitoramento FinOps e revisão trimestral do portfólio contratado.")
    return recs


def list_dashboard_clientes(limit: int = 50) -> list[dict[str, Any]]:
    return [
        {"id": c.id, "nome": c.nome, "ativo": c.ativo}
        for c in Cliente.objects.filter(ativo=True).order_by("nome")[:limit]
    ]
