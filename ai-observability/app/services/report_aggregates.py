"""Aggregate marketplace + telemetry data for PDF/HTML reports."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.repositories.postgres import get_session_factory
from app.services.analytics import AnalyticsService
from app.services.date_range import resolve_dashboard_range
from app.services.marketplace_sync import MarketplaceSyncService
from app.telemetry.context import TelemetryContext, get_context, set_context


async def _marketplace_stats(
    cliente_id: int | None,
    since: datetime,
    until: datetime,
) -> dict[str, Any]:
    factory = get_session_factory()
    cid_filter = "AND s.cliente_id = :cid" if cliente_id is not None else ""
    params: dict[str, Any] = {"since": since, "until": until}
    if cliente_id is not None:
        params["cid"] = cliente_id

    async with factory() as db:
        try:
            row = (
                await db.execute(
                    text(
                        f"""
                        SELECT
                          COUNT(DISTINCT s.id),
                          COUNT(m.id) FILTER (WHERE m.role = 'user'),
                          COUNT(m.id) FILTER (WHERE m.role = 'assistant'),
                          COALESCE(SUM(m.estimated_cost_usd) FILTER (WHERE m.role = 'assistant'), 0),
                          COALESCE(SUM(m.prompt_tokens) FILTER (WHERE m.role = 'assistant'), 0),
                          COALESCE(SUM(m.completion_tokens) FILTER (WHERE m.role = 'assistant'), 0)
                        FROM cloud_marketplace_copilot_copilotsession s
                        LEFT JOIN cloud_marketplace_copilot_copilotmessage m ON m.session_id = s.id
                          AND m.consulted_at >= :since AND m.consulted_at <= :until
                        WHERE 1=1 {cid_filter}
                        """
                    ),
                    params,
                )
            ).one()
        except Exception:
            return {
                "sessions": 0,
                "user_messages": 0,
                "assistant_messages": 0,
                "total_cost_usd": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
            }

        traces_by_intent: list[dict] = []
        traces_by_endpoint: list[dict] = []
        models_usage: list[dict] = []
        try:
            traces_by_intent = [
                {"intent": str(r[0]), "count": int(r[1])}
                for r in (
                    await db.execute(
                        text(
                            f"""
                            SELECT intent, COUNT(*) FROM cloud_marketplace_copilot_copilottrace t
                            WHERE t.created_at >= :since AND t.created_at <= :until
                            {("AND t.cliente_id = :cid" if cliente_id else "")}
                            GROUP BY intent ORDER BY COUNT(*) DESC LIMIT 10
                            """
                        ),
                        params,
                    )
                ).fetchall()
            ]
            traces_by_endpoint = [
                {"endpoint": str(r[0]), "count": int(r[1])}
                for r in (
                    await db.execute(
                        text(
                            f"""
                            SELECT endpoint, COUNT(*) FROM cloud_marketplace_copilot_copilottrace t
                            WHERE t.created_at >= :since AND t.created_at <= :until
                            {("AND t.cliente_id = :cid" if cliente_id else "")}
                            GROUP BY endpoint ORDER BY COUNT(*) DESC LIMIT 10
                            """
                        ),
                        params,
                    )
                ).fetchall()
            ]
            models_usage = [
                {"model": str(r[0] or "—"), "messages": int(r[1]), "cost_usd": float(r[2] or 0)}
                for r in (
                    await db.execute(
                        text(
                            f"""
                            SELECT m.llm_model, COUNT(*), COALESCE(SUM(m.estimated_cost_usd), 0)
                            FROM cloud_marketplace_copilot_copilotmessage m
                            JOIN cloud_marketplace_copilot_copilotsession s ON m.session_id = s.id
                            WHERE m.role = 'assistant'
                              AND m.consulted_at >= :since AND m.consulted_at <= :until
                            {cid_filter}
                            GROUP BY m.llm_model ORDER BY COUNT(*) DESC LIMIT 8
                            """
                        ),
                        params,
                    )
                ).fetchall()
            ]
        except Exception:
            pass

        rag_docs = 0
        try:
            rag_docs = int(
                await db.scalar(
                    text(
                        f"""
                        SELECT COUNT(*) FROM cloud_marketplace_copilot_copilotragdocument d
                        WHERE d.created_at >= :since AND d.created_at <= :until
                        {("AND (d.cliente_id = :cid OR d.cliente_id IS NULL)" if cliente_id else "")}
                        """
                    ),
                    params,
                )
                or 0
            )
        except Exception:
            rag_docs = 0

    return {
        "sessions": int(row[0] or 0),
        "user_messages": int(row[1] or 0),
        "assistant_messages": int(row[2] or 0),
        "total_cost_usd": float(row[3] or 0),
        "prompt_tokens": int(row[4] or 0),
        "completion_tokens": int(row[5] or 0),
        "traces_by_intent": traces_by_intent,
        "traces_by_endpoint": traces_by_endpoint,
        "models_usage": models_usage,
        "rag_documents_indexed": rag_docs,
    }


async def gather_report_context(
    *,
    tenant_id: str | None,
    days: int = 7,
    date_from=None,
    date_to=None,
    scope: str = "tenant",
) -> dict[str, Any]:
    """Unified context: live dashboard + marketplace aggregates (+ multi-tenant for executive)."""
    period_start, period_end, period_label = resolve_dashboard_range(
        days=days, date_from=date_from, date_to=date_to
    )
    sync = MarketplaceSyncService()
    tenants = await sync.list_tenants()

    live_by_tenant: dict[str, Any] = {}
    mp_by_tenant: dict[str, Any] = {}

    target_tenants = tenants if scope == "all" else ([tenant_id] if tenant_id else tenants[:1])
    analytics = AnalyticsService()

    total_cost = 0.0
    total_events = 0
    health_scores: list[float] = []
    workflow_scores: list[float] = []

    base_ctx = get_context()

    for tid in target_tenants:
        if not tid:
            continue
        tid_str = str(tid)
        # Relatório multi-tenant (executivo): alinhar contexto ao tenant da iteração.
        set_context(
            TelemetryContext(
                tenant_id=tid_str,
                trace_id=(base_ctx.trace_id if base_ctx else f"report-{tid_str}"),
            )
        )
        live = await analytics.live_dashboard(
            tid_str, days=days, date_from=date_from, date_to=date_to
        )
        live_by_tenant[tid_str] = live.model_dump(mode="json")
        cid = int(tid_str) if tid_str.isdigit() else None
        mp = await _marketplace_stats(cid, period_start, period_end)
        mp_by_tenant[tid_str] = mp
        total_cost += mp.get("total_cost_usd", 0)
        total_events += live.events_in_period
        health_scores.append(live.ai_health_score)
        workflow_scores.append(live.workflow_efficiency_score)

    if base_ctx:
        set_context(base_ctx)

    primary_tid = str(tenant_id or (target_tenants[0] if target_tenants else "1"))
    primary_live = live_by_tenant.get(primary_tid)
    primary_mp = mp_by_tenant.get(primary_tid, {})

    return {
        "scope": scope,
        "tenant_id": primary_tid,
        "tenants": target_tenants,
        "period_start": period_start,
        "period_end": period_end,
        "period_label": period_label,
        "generated_at": datetime.now(timezone.utc),
        "live": primary_live,
        "marketplace": primary_mp,
        "live_by_tenant": live_by_tenant,
        "marketplace_by_tenant": mp_by_tenant,
        "rollup": {
            "total_cost_usd": round(total_cost, 4),
            "total_events": total_events,
            "avg_health_score": round(sum(health_scores) / len(health_scores), 3)
            if health_scores
            else 0,
            "avg_workflow_score": round(sum(workflow_scores) / len(workflow_scores), 3)
            if workflow_scores
            else 0,
            "tenant_count": len(target_tenants),
        },
    }
