"""Build executive, managerial and operational reports from aggregated context."""

from __future__ import annotations

from typing import Any

from app.models.report_schemas import BusinessReport, ReportSection
from app.services.report_aggregates import gather_report_context


def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def _usd(v: float) -> str:
    return f"USD {v:,.4f}"


def _live(ctx: dict[str, Any]) -> dict[str, Any]:
    return ctx.get("live") or {}


def _mp(ctx: dict[str, Any]) -> dict[str, Any]:
    return ctx.get("marketplace") or {}


def _rollup(ctx: dict[str, Any]) -> dict[str, Any]:
    return ctx.get("rollup") or {}


def build_executive_report(ctx: dict[str, Any]) -> BusinessReport:
    live = _live(ctx)
    mp = _mp(ctx)
    roll = _rollup(ctx)
    scope = ctx.get("scope", "tenant")
    health = float(live.get("ai_health_score") or roll.get("avg_health_score") or 0)
    workflow = float(live.get("workflow_efficiency_score") or roll.get("avg_workflow_score") or 0)
    halluc = float(live.get("hallucination_rate") or 0)
    cost = float(roll.get("total_cost_usd") or mp.get("total_cost_usd") or 0)
    events = int(roll.get("total_events") or live.get("events_in_period") or 0)
    sec = int(live.get("security_events_24h") or 0)
    tenants_n = int(roll.get("tenant_count") or 1)

    summary = (
        f"No período {ctx.get('period_label', '')}, a plataforma de copilot registrou "
        f"{events:,} eventos de telemetria"
        + (f" em {tenants_n} tenant(s)." if scope == "all" else ".")
        + f" O AI Health Score médio é {_pct(health)} e a eficiência de workflow {_pct(workflow)}. "
        f"Custo estimado de LLM: {_usd(cost)}. "
        + (f"Foram detectados {sec} evento(s) de segurança nas últimas 24h — revisar política de intent e bloqueios."
           if sec else "Não há alertas críticos de segurança nas últimas 24h.")
    )

    recs: list[str] = []
    if health < 0.85:
        recs.append("Investir em qualidade de respostas (RAG, prompts e avaliação de alucinação).")
    if halluc > 0.05:
        recs.append("Revisar base de conhecimento e thresholds de confiança do RAG.")
    if cost > 100:
        recs.append("Avaliar otimização de modelos (tier mais econômico) e cache de contexto.")
    if sec > 0:
        recs.append("Apresentar ao comitê de risco o relatório de eventos de segurança e mitigação.")
    if not recs:
        recs.append("Manter investimento em observabilidade e expansão controlada por tenant.")

    return BusinessReport(
        report_type="executive",
        title="Relatório Executivo — Copilot AI",
        subtitle="Visão para CEO e Board",
        tenant_id=ctx.get("tenant_id"),
        scope=scope,
        period_label=ctx.get("period_label", ""),
        date_from=ctx.get("period_start"),
        date_to=ctx.get("period_end"),
        generated_at=ctx["generated_at"],
        executive_summary=summary,
        kpis={
            "ai_health_score": health,
            "workflow_efficiency": workflow,
            "hallucination_rate": halluc,
            "total_cost_usd": cost,
            "events_in_period": events,
            "security_events_24h": sec,
            "tenants": tenants_n,
            "sessions": mp.get("sessions", 0),
        },
        sections=[
            ReportSection(
                title="Indicadores estratégicos",
                items=[
                    {"indicador": "AI Health Score", "valor": _pct(health)},
                    {"indicador": "Eficiência de workflow", "valor": _pct(workflow)},
                    {"indicador": "Taxa de alucinação", "valor": _pct(halluc)},
                    {"indicador": "Custo LLM (período)", "valor": _usd(cost)},
                    {"indicador": "Sessões de chat", "valor": str(mp.get("sessions", 0))},
                    {"indicador": "Mensagens (usuário / assistente)", "valor": f"{mp.get('user_messages', 0)} / {mp.get('assistant_messages', 0)}"},
                ],
            ),
            ReportSection(
                title="Risco e conformidade",
                items=[
                    {"item": "Eventos de segurança (24h)", "valor": str(sec)},
                    {"item": "Escopo do relatório", "valor": "Todos os tenants" if scope == "all" else f"Tenant {ctx.get('tenant_id')}"},
                ],
                narrative="Eventos derivados da camada de intent, bloqueios e telemetria de segurança sincronizada com o marketplace.",
            ),
        ],
        recommendations=recs,
    )


def build_managerial_report(ctx: dict[str, Any]) -> BusinessReport:
    live = _live(ctx)
    mp = _mp(ctx)
    pipeline = (live.get("pipeline_latency_1h") or {}).get("phases") or []
    latency = live.get("latency_1h") or {}
    models = mp.get("models_usage") or []
    intents = mp.get("traces_by_intent") or []

    phase_rows = [
        {
            "fase": p.get("label") or p.get("phase"),
            "p50_ms": p.get("p50_ms"),
            "p95_ms": p.get("p95_ms"),
            "amostras": p.get("samples"),
        }
        for p in pipeline
    ]

    summary = (
        f"Relatório gerencial do tenant {ctx.get('tenant_id')} — {ctx.get('period_label', '')}. "
        f"Pipeline com {len(phase_rows)} fases medidas; "
        f"custo no período {_usd(float(mp.get('total_cost_usd') or 0))}. "
        f"{len(models)} modelo(s) em uso; principais intents: "
        + (", ".join(f"{i['intent']} ({i['count']})" for i in intents[:3]) if intents else "n/d")
        + "."
    )

    recs: list[str] = []
    total_p95 = (live.get("pipeline_latency_1h") or {}).get("total_p95_ms")
    if total_p95 and total_p95 > 8000:
        recs.append("Latência P95 do pipeline acima de 8s — priorizar otimização de RAG e LLM.")
    if float(mp.get("total_cost_usd") or 0) > 50:
        recs.append("Definir budget por equipe e alertas de custo no Grafana.")
    if mp.get("rag_documents_indexed", 0) == 0:
        recs.append("Indexar documentos na base RAG para melhorar cobertura de respostas.")
    if not recs:
        recs.append("Acompanhar semanalmente AI Health e custo por modelo.")

    lat_items = []
    for key, label in [
        ("rag_retrieval", "RAG retrieval"),
        ("llm_execution", "LLM execution"),
        ("end_to_end", "End-to-end"),
    ]:
        block = latency.get(key) or {}
        if block.get("samples"):
            lat_items.append({
                "metrica": label,
                "p95": f"{block.get('p95_ms', 0):.0f} ms",
                "p99": f"{block.get('p99_ms', 0):.0f} ms",
                "amostras": block.get("samples"),
            })

    return BusinessReport(
        report_type="managerial",
        title="Relatório Gerencial — Copilot AI",
        subtitle="Gestão de performance, custo e uso",
        tenant_id=ctx.get("tenant_id"),
        scope=ctx.get("scope", "tenant"),
        period_label=ctx.get("period_label", ""),
        date_from=ctx.get("period_start"),
        date_to=ctx.get("period_end"),
        generated_at=ctx["generated_at"],
        executive_summary=summary,
        kpis={
            "total_cost_usd": mp.get("total_cost_usd"),
            "prompt_tokens": mp.get("prompt_tokens"),
            "completion_tokens": mp.get("completion_tokens"),
            "sessions": mp.get("sessions"),
            "rag_docs_indexed": mp.get("rag_documents_indexed"),
        },
        sections=[
            ReportSection(title="Latência por componente", items=lat_items or [{"metrica": "—", "p95": "Sem dados"}]),
            ReportSection(title="Pipeline — tempo por etapa", items=phase_rows or [{"fase": "Sem amostras no período"}]),
            ReportSection(
                title="Uso por modelo LLM",
                items=[
                    {"modelo": m["model"], "mensagens": m["messages"], "custo_usd": f"{m['cost_usd']:.4f}"}
                    for m in models
                ]
                or [{"modelo": "Nenhum registro"}],
            ),
            ReportSection(
                title="Traces por intent",
                items=[{"intent": i["intent"], "quantidade": i["count"]} for i in intents]
                or [{"intent": "Nenhum trace no período"}],
            ),
        ],
        recommendations=recs,
    )


def build_operational_report(ctx: dict[str, Any]) -> BusinessReport:
    live = _live(ctx)
    mp = _mp(ctx)
    recent = live.get("recent_events") or []
    security = live.get("security_events") or []
    costed = live.get("costed_messages") or []
    endpoints = mp.get("traces_by_endpoint") or []
    by_type = live.get("events_by_type_1h") or {}

    summary = (
        f"Relatório operacional — tenant {ctx.get('tenant_id')}, {ctx.get('period_label', '')}. "
        f"{len(recent)} eventos recentes na amostra; "
        f"{len(security)} evento(s) de segurança no período; "
        f"{len(costed)} consultas com custo calculado."
    )

    type_items = [{"tipo": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])[:12]]

    return BusinessReport(
        report_type="operational",
        title="Relatório Operacional — Copilot AI",
        subtitle="Telemetria, traces e incidentes",
        tenant_id=ctx.get("tenant_id"),
        scope=ctx.get("scope", "tenant"),
        period_label=ctx.get("period_label", ""),
        date_from=ctx.get("period_start"),
        date_to=ctx.get("period_end"),
        generated_at=ctx["generated_at"],
        executive_summary=summary,
        kpis={
            "events_last_hour": live.get("events_last_hour"),
            "llm_completions_1h": live.get("llm_completions_1h"),
            "rag_retrievals_1h": live.get("rag_retrievals_1h"),
            "input_tokens_1h": live.get("input_tokens_1h"),
            "output_tokens_1h": live.get("output_tokens_1h"),
        },
        sections=[
            ReportSection(title="Eventos por tipo (última hora)", items=type_items or [{"tipo": "nenhum"}]),
            ReportSection(
                title="Endpoints (traces)",
                items=[{"endpoint": e["endpoint"], "count": e["count"]} for e in endpoints]
                or [{"endpoint": "—"}],
            ),
            ReportSection(
                title="Últimas consultas com custo",
                items=[
                    {
                        "quando": (c.get("consulted_at") or "")[:19],
                        "modelo": c.get("llm_model"),
                        "tokens_in": c.get("prompt_tokens"),
                        "tokens_out": c.get("completion_tokens"),
                        "custo_usd": c.get("estimated_cost_usd"),
                    }
                    for c in costed[:15]
                ],
            ),
            ReportSection(
                title="Eventos de segurança",
                items=[
                    {
                        "hora": (s.get("created_at") or "")[:19],
                        "evento": s.get("event"),
                        "severidade": s.get("severity"),
                        "trace": (s.get("trace_id") or "")[:16],
                    }
                    for s in security[:20]
                ]
                or [{"evento": "Nenhum no período"}],
            ),
            ReportSection(
                title="Telemetria recente",
                items=[
                    {
                        "hora": (r.get("created_at") or "")[:19],
                        "tipo": r.get("event_type"),
                        "ms": r.get("processing_ms"),
                        "trace": (r.get("trace_id") or "")[:12],
                    }
                    for r in recent[:25]
                ],
            ),
        ],
        recommendations=[
            "Monitorar fila de ingestão e latência P99 do LLM em turno de plantão.",
            "Validar sync marketplace se traces estiverem defasados.",
        ],
    )


async def build_report(
    report_type: str,
    *,
    tenant_id: str | None,
    days: int = 7,
    date_from=None,
    date_to=None,
    scope: str | None = None,
) -> BusinessReport:
    rtype = report_type.lower().strip()
    if rtype in ("executive", "executivo", "ceo"):
        effective_scope = scope or "all"
    else:
        effective_scope = scope or "tenant"

    ctx = await gather_report_context(
        tenant_id=tenant_id,
        days=days,
        date_from=date_from,
        date_to=date_to,
        scope=effective_scope,
    )

    if rtype in ("executive", "executivo", "ceo"):
        return build_executive_report(ctx)
    if rtype in ("managerial", "gerencial", "management"):
        return build_managerial_report(ctx)
    if rtype in ("operational", "operacional", "ops"):
        return build_operational_report(ctx)
    raise ValueError(f"Tipo de relatório inválido: {report_type}")
