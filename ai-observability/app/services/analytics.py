"""Dashboard aggregation and tenant health scores."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import Integer, cast, func, select, text

from app.models.orm import SecurityEventORM, TelemetryEventORM
from app.models.schemas import (
    EventMinuteBucket,
    EventTimingPoint,
    LatencyMetricsBlock,
    LatencyPercentiles,
    LiveDashboardResponse,
    RagLlmComparisonPoint,
    RecentTelemetryRow,
    SecurityEventRow,
    TenantHealthScore,
)

from app.services.dashboard_limits import LIVE_CONSULTATION_LIMIT, TIMING_PAIR_FETCH_LIMIT
from app.services.agent_latency_stats import agent_latencies_by_name
from app.services.latency_stats import (
    merge_percentiles,
    percentiles_from_prometheus_histogram,
    percentiles_from_telemetry,
    percentiles_from_values,
    pipeline_latency_from_telemetry,
)
from app.repositories.postgres import get_session_factory
from app.config.settings import get_settings
from app.services.date_range import resolve_dashboard_range
from app.services.marketplace_costs import list_costed_messages, list_token_prices
from app.services.marketplace_sync import MarketplaceSyncService
from app.services.metrics_snapshot import prometheus_tenant_snapshot
from app.services.judge_analytics import (
    JUDGE_EVENT_TYPES,
    aggregate_judge_metrics,
    judge_hallucination_rate_from_telemetry,
    judge_latency_percentiles,
    judge_recent_to_timing_points,
    _judge_preview,
)
from app.services.tenant_scope import tenant_ids_for_dashboard
from app.telemetry.context import assert_tenant_access


def _processing_ms_from_payload(payload: dict, event_type: str) -> float | None:
    """Total processing time in ms for a telemetry row, when present in payload."""
    keys_by_type: dict[str, tuple[str, ...]] = {
        "llm.execution.completed": ("end_to_end_latency_ms", "latency_ms"),
        "rag.retrieval.completed": ("retrieval_latency_ms", "latency_ms"),
        "tool.execution.completed": ("latency_ms",),
        "workflow.completed": ("duration_ms", "latency_ms"),
        "workflow.failed": ("duration_ms", "latency_ms"),
        "agent.execution.completed": ("latency_ms",),
        "agent.execution.failed": ("latency_ms",),
        "judge.execution.completed": ("latency_ms",),
        "judge.execution.blocked": ("latency_ms",),
    }
    keys = keys_by_type.get(
        event_type,
        ("end_to_end_latency_ms", "latency_ms", "duration_ms", "retrieval_latency_ms"),
    )
    for key in keys:
        raw = payload.get(key)
        if raw is None:
            continue
        try:
            value = float(raw)
            if value > 0:
                return round(value, 2)
        except (TypeError, ValueError):
            continue
    return None


def _rows_to_timing_points(rows: list) -> list[EventTimingPoint]:
    out: list[EventTimingPoint] = []
    for row in rows:
        if not isinstance(row.payload, dict):
            continue
        ms = _processing_ms_from_payload(row.payload, row.event_type)
        if ms is None:
            continue
        out.append(
            EventTimingPoint(
                created_at=row.created_at,
                processing_ms=ms,
                trace_id=(row.trace_id or "")[:24] or None,
            )
        )
    return out


def _index_timing_by_trace(rows: list) -> dict[str, tuple[datetime, float]]:
    """Mantem o evento mais recente por trace_id."""
    by_trace: dict[str, tuple[datetime, float]] = {}
    for row in rows:
        tid = (row.trace_id or "").strip()
        if not tid or not isinstance(row.payload, dict):
            continue
        ms = _processing_ms_from_payload(row.payload, row.event_type)
        if ms is None:
            continue
        prev = by_trace.get(tid)
        if prev is None or row.created_at >= prev[0]:
            by_trace[tid] = (row.created_at, ms)
    return by_trace


def _percentiles_from_telemetry_rows(rows: list, event_type: str) -> LatencyPercentiles:
    """Percentis a partir das ultimas N linhas de telemetria (consultas)."""
    values: list[float] = []
    for row in rows:
        if not isinstance(row.payload, dict):
            continue
        ms = _processing_ms_from_payload(row.payload, event_type)
        if ms is not None and ms > 0:
            values.append(ms)
    return percentiles_from_values(values)


def _build_rag_llm_comparison(
    rag_rows: list,
    llm_rows: list,
    *,
    limit: int = LIVE_CONSULTATION_LIMIT,
) -> list[RagLlmComparisonPoint]:
    rag_map = _index_timing_by_trace(rag_rows)
    llm_map = _index_timing_by_trace(llm_rows)
    traces = set(rag_map) | set(llm_map)
    min_dt = datetime.min.replace(tzinfo=timezone.utc)

    def latest_activity(trace_id: str) -> datetime:
        return max(rag_map.get(trace_id, (min_dt, 0))[0], llm_map.get(trace_id, (min_dt, 0))[0])

    ordered = sorted(traces, key=latest_activity, reverse=True)[:limit]
    ordered.reverse()

    out: list[RagLlmComparisonPoint] = []
    for tid in ordered:
        rag = rag_map.get(tid)
        llm = llm_map.get(tid)
        created = latest_activity(tid)
        out.append(
            RagLlmComparisonPoint(
                created_at=created,
                trace_id=tid[:12] or None,
                rag_processing_ms=rag[1] if rag else None,
                llm_processing_ms=llm[1] if llm else None,
            )
        )
    return out


class AnalyticsService:
    async def tenant_health(
        self,
        tenant_id: str,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> TenantHealthScore:
        assert_tenant_access(tenant_id)
        scope_ids = tenant_ids_for_dashboard(tenant_id)
        if since is None:
            since = datetime.now(timezone.utc) - timedelta(hours=24)
        factory = get_session_factory()
        async with factory() as db:
            period_filters = [
                TelemetryEventORM.tenant_id.in_(scope_ids),
                TelemetryEventORM.created_at >= since,
            ]
            if until is not None:
                period_filters.append(TelemetryEventORM.created_at <= until)

            total = await db.scalar(
                select(func.count()).select_from(TelemetryEventORM).where(*period_filters)
            )
            hallucinations = await db.scalar(
                select(func.count())
                .select_from(TelemetryEventORM)
                .where(
                    *period_filters,
                    TelemetryEventORM.event_type == "hallucination.detected",
                )
            )
            failures = await db.scalar(
                select(func.count())
                .select_from(TelemetryEventORM)
                .where(
                    *period_filters,
                    TelemetryEventORM.event_type.in_(("workflow.failed", "tool.execution.failed")),
                )
            )
            judge_hall = await judge_hallucination_rate_from_telemetry(
                db,
                tenant_ids=scope_ids,
                period_start=since,
                period_end=until or datetime.now(timezone.utc),
            )
            judge_blocks = await db.scalar(
                select(func.count())
                .select_from(TelemetryEventORM)
                .where(
                    *period_filters,
                    TelemetryEventORM.event_type == "judge.execution.blocked",
                )
            )
            judge_total = await db.scalar(
                select(func.count())
                .select_from(TelemetryEventORM)
                .where(
                    *period_filters,
                    TelemetryEventORM.event_type.in_(JUDGE_EVENT_TYPES),
                )
            )

        total = int(total or 0)
        hall = int(hallucinations or 0)
        fail = int(failures or 0)
        event_hall_rate = (hall / total) if total else 0.0
        if judge_hall is not None:
            # Risco de desancoragem semântica (Judge), não taxa literal de eventos detectados
            hall_rate = round(event_hall_rate * 0.15 + float(judge_hall) * 0.85, 4)
        else:
            hall_rate = event_hall_rate
        fail_rate = (fail / total) if total else 0.0
        judge_block_rate = (
            int(judge_blocks or 0) / int(judge_total or 1) if int(judge_total or 0) > 0 else 0.0
        )
        ai_health = max(
            0.0,
            1.0 - (hall_rate * 0.5 + fail_rate * 0.3 + judge_block_rate * 0.2),
        )
        workflow_eff = max(0.0, 1.0 - fail_rate)

        return TenantHealthScore(
            tenant_id=tenant_id,
            ai_health_score=round(ai_health, 3),
            workflow_efficiency_score=round(workflow_eff, 3),
            hallucination_rate=round(hall_rate, 4),
            avg_rag_similarity=0.0,
            token_cost_usd_24h=0.0,
        )

    async def live_dashboard(
        self,
        tenant_id: str,
        *,
        days: int = 7,
        date_from: datetime | date | None = None,
        date_to: datetime | date | None = None,
    ) -> LiveDashboardResponse:
        assert_tenant_access(tenant_id)
        scope_ids = tenant_ids_for_dashboard(tenant_id)
        settings = get_settings()
        period_start, period_end, period_label = resolve_dashboard_range(
            days=days, date_from=date_from, date_to=date_to
        )
        if settings.marketplace_sync_enabled:
            span_h = min(720, int((period_end - period_start).total_seconds() / 3600) + 2)
            sync_hours = max(span_h, settings.marketplace_sync_hours)
            await MarketplaceSyncService(settings=settings).sync_tenant(tenant_id, hours=sync_hours)
        now = datetime.now(timezone.utc)

        health = await self.tenant_health(tenant_id, since=period_start, until=period_end)
        factory = get_session_factory()

        telemetry_period = (
            TelemetryEventORM.tenant_id.in_(scope_ids),
            TelemetryEventORM.created_at >= period_start,
            TelemetryEventORM.created_at <= period_end,
        )
        security_period = (
            SecurityEventORM.tenant_id.in_(scope_ids),
            SecurityEventORM.created_at >= period_start,
            SecurityEventORM.created_at <= period_end,
        )

        async with factory() as db:
            events_period = int(
                await db.scalar(
                    select(func.count()).select_from(TelemetryEventORM).where(*telemetry_period)
                )
                or 0
            )
            llm_period = int(
                await db.scalar(
                    select(func.count())
                    .select_from(TelemetryEventORM)
                    .where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "llm.execution.completed",
                    )
                )
                or 0
            )
            rag_period = int(
                await db.scalar(
                    select(func.count())
                    .select_from(TelemetryEventORM)
                    .where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "rag.retrieval.completed",
                    )
                )
                or 0
            )
            agent_period = int(
                await db.scalar(
                    select(func.count())
                    .select_from(TelemetryEventORM)
                    .where(
                        *telemetry_period,
                        TelemetryEventORM.event_type.in_(
                            ("agent.execution.completed", "agent.execution.failed")
                        ),
                    )
                )
                or 0
            )
            judge_metrics = await aggregate_judge_metrics(
                db,
                tenant_ids=scope_ids,
                period_start=period_start,
                period_end=period_end,
            )
            judge_period = int(judge_metrics.executions_total or 0)
            security_period_count = int(
                await db.scalar(
                    select(func.count()).select_from(SecurityEventORM).where(*security_period)
                )
                or 0
            )
            security_rows = (
                await db.execute(
                    select(SecurityEventORM)
                    .where(*security_period)
                    .order_by(SecurityEventORM.created_at.desc())
                    .limit(50)
                )
            ).scalars().all()

            input_tok = int(
                await db.scalar(
                    select(
                        func.coalesce(
                            func.sum(
                                cast(
                                    TelemetryEventORM.payload["input_tokens"].astext,
                                    Integer,
                                )
                            ),
                            0,
                        )
                    ).where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "llm.execution.completed",
                    )
                )
                or 0
            )
            output_tok = int(
                await db.scalar(
                    select(
                        func.coalesce(
                            func.sum(
                                cast(
                                    TelemetryEventORM.payload["output_tokens"].astext,
                                    Integer,
                                )
                            ),
                            0,
                        )
                    ).where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "llm.execution.completed",
                    )
                )
                or 0
            )

            type_rows = (
                await db.execute(
                    select(TelemetryEventORM.event_type, func.count())
                    .where(*telemetry_period)
                    .group_by(TelemetryEventORM.event_type)
                )
            ).all()
            events_by_type = {row[0]: int(row[1]) for row in type_rows}

            span = period_end - period_start
            if span <= timedelta(hours=2):
                time_bucket = func.date_trunc("minute", TelemetryEventORM.created_at).label("bucket")
                label_fmt = "%d/%m %H:%M"
            elif span <= timedelta(hours=48):
                time_bucket = func.date_trunc("hour", TelemetryEventORM.created_at).label("bucket")
                label_fmt = "%d/%m %H:00"
            else:
                time_bucket = func.date_trunc("day", TelemetryEventORM.created_at).label("bucket")
                label_fmt = "%d/%m"

            bucket_rows = (
                await db.execute(
                    select(time_bucket, func.count())
                    .where(*telemetry_period)
                    .group_by(time_bucket)
                    .order_by(time_bucket)
                )
            ).all()
            per_minute = [
                EventMinuteBucket(
                    minute=row[0].astimezone(timezone.utc).strftime(label_fmt),
                    count=int(row[1]),
                )
                for row in bucket_rows
            ]

            recent_rows = (
                await db.execute(
                    select(TelemetryEventORM)
                    .where(*telemetry_period)
                    .order_by(TelemetryEventORM.created_at.desc())
                    .limit(LIVE_CONSULTATION_LIMIT)
                )
            ).scalars().all()

            rag_timing_rows = list(
                reversed(
                    (
                        await db.execute(
                            select(TelemetryEventORM)
                            .where(
                                *telemetry_period,
                                TelemetryEventORM.event_type == "rag.retrieval.completed",
                            )
                            .order_by(TelemetryEventORM.created_at.desc())
                            .limit(LIVE_CONSULTATION_LIMIT)
                        )
                    )
                    .scalars()
                    .all()
                )
            )

            llm_timing_rows = list(
                reversed(
                    (
                        await db.execute(
                            select(TelemetryEventORM)
                            .where(
                                *telemetry_period,
                                TelemetryEventORM.event_type == "llm.execution.completed",
                            )
                            .order_by(TelemetryEventORM.created_at.desc())
                            .limit(LIVE_CONSULTATION_LIMIT)
                        )
                    )
                    .scalars()
                    .all()
                )
            )

            rag_pair_rows = (
                await db.execute(
                    select(TelemetryEventORM)
                    .where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "rag.retrieval.completed",
                    )
                    .order_by(TelemetryEventORM.created_at.desc())
                    .limit(TIMING_PAIR_FETCH_LIMIT)
                )
            ).scalars().all()

            llm_pair_rows = (
                await db.execute(
                    select(TelemetryEventORM)
                    .where(
                        *telemetry_period,
                        TelemetryEventORM.event_type == "llm.execution.completed",
                    )
                    .order_by(TelemetryEventORM.created_at.desc())
                    .limit(TIMING_PAIR_FETCH_LIMIT)
                )
            ).scalars().all()

            llm_lat = _percentiles_from_telemetry_rows(
                list(llm_timing_rows), "llm.execution.completed"
            )
            if llm_lat.samples == 0:
                llm_lat = merge_percentiles(
                    await percentiles_from_telemetry(
                        db,
                        tenant_id=tenant_id,
                        since=period_start,
                        until=period_end,
                        event_type="llm.execution.completed",
                        payload_key="llm_latency_ms",
                    ),
                    percentiles_from_prometheus_histogram(tenant_id, "ai_llm_latency_seconds"),
                )
            rag_lat = _percentiles_from_telemetry_rows(
                list(rag_timing_rows), "rag.retrieval.completed"
            )
            if rag_lat.samples == 0:
                rag_lat = merge_percentiles(
                    await percentiles_from_telemetry(
                        db,
                        tenant_id=tenant_id,
                        since=period_start,
                        until=period_end,
                        event_type="rag.retrieval.completed",
                        payload_key="retrieval_latency_ms",
                    ),
                    percentiles_from_prometheus_histogram(tenant_id, "ai_rag_retrieval_latency_seconds"),
                )
            tool_lat = merge_percentiles(
                await percentiles_from_telemetry(
                    db,
                    tenant_id=tenant_id,
                    since=period_start,
                    until=period_end,
                    event_type="tool.execution.completed",
                    payload_key="latency_ms",
                ),
                percentiles_from_prometheus_histogram(tenant_id, "ai_tool_latency_seconds"),
            )
            workflow_lat = merge_percentiles(
                await percentiles_from_telemetry(
                    db,
                    tenant_id=tenant_id,
                    since=period_start,
                    until=period_end,
                    event_type="workflow.completed",
                    payload_key="duration_ms",
                ),
                percentiles_from_prometheus_histogram(tenant_id, "ai_workflow_duration_seconds"),
            )
            agent_lat_map = await agent_latencies_by_name(
                db,
                tenant_id=tenant_id,
                since=period_start,
                until=period_end,
            )
            judge_lat_vals = [
                float(r.latency_ms)
                for r in judge_metrics.recent
                if r.latency_ms is not None and float(r.latency_ms) > 0
            ]
            judge_lat = percentiles_from_values(judge_lat_vals)
            if judge_lat.samples == 0:
                judge_lat = merge_percentiles(
                    await judge_latency_percentiles(
                        db,
                        tenant_id=tenant_id,
                        period_start=period_start,
                        period_end=period_end,
                    ),
                    await percentiles_from_telemetry(
                        db,
                        tenant_id=tenant_id,
                        since=period_start,
                        until=period_end,
                        event_type="judge.execution.blocked",
                        payload_key="latency_ms",
                    ),
                )
            latency_1h = LatencyMetricsBlock(
                llm=llm_lat,
                rag=rag_lat,
                tool=tool_lat,
                workflow=workflow_lat,
                judge=judge_lat,
                agents=agent_lat_map,
            )
            pipeline_latency_1h = await pipeline_latency_from_telemetry(
                db,
                tenant_id=tenant_id,
                since=period_start,
                until=period_end,
                period_label=period_label,
                consultation_limit=LIVE_CONSULTATION_LIMIT,
            )

            total_cost_period = 0.0
            if tenant_id.isdigit():
                try:
                    total_cost_period = float(
                        await db.scalar(
                            text(
                                """
                                SELECT COALESCE(SUM(m.estimated_cost_usd), 0)
                                FROM cloud_marketplace_copilot_copilotmessage m
                                JOIN cloud_marketplace_copilot_copilotsession s ON m.session_id = s.id
                                WHERE s.cliente_id = :cid
                                  AND m.role = 'assistant'
                                  AND m.consulted_at >= :since
                                  AND m.consulted_at <= :until
                                """
                            ),
                            {
                                "cid": int(tenant_id),
                                "since": period_start,
                                "until": period_end,
                            },
                        )
                        or 0
                    )
                except Exception:
                    total_cost_period = 0.0

        security_events = [
            SecurityEventRow(
                event=row.event,
                severity=row.severity,
                trace_id=row.trace_id,
                detail=(row.detail or "")[:500],
                created_at=row.created_at,
            )
            for row in security_rows
        ]

        token_prices = await list_token_prices()
        costed_messages = await list_costed_messages(
            tenant_id,
            limit=LIVE_CONSULTATION_LIMIT,
            since=period_start,
            until=period_end,
        )

        recent: list[RecentTelemetryRow] = []
        for row in recent_rows:
            preview = None
            processing_ms = None
            if isinstance(row.payload, dict):
                if row.event_type in JUDGE_EVENT_TYPES:
                    preview = _judge_preview(row.payload, row.event_type)
                else:
                    preview = (
                        row.payload.get("reply_preview")
                        or row.payload.get("model")
                        or row.payload.get("tool")
                    )
                if not preview and row.payload.get("agent"):
                    preview = str(row.payload.get("agent"))
                    if row.payload.get("action"):
                        preview = f"{preview} · {row.payload.get('action')}"
                if preview is not None:
                    preview = str(preview)[:120]
                processing_ms = _processing_ms_from_payload(row.payload, row.event_type)
            recent.append(
                RecentTelemetryRow(
                    event_type=row.event_type,
                    trace_id=row.trace_id,
                    severity=row.severity,
                    service=row.service,
                    created_at=row.created_at,
                    preview=preview,
                    processing_ms=processing_ms,
                )
            )

        return LiveDashboardResponse(
            tenant_id=tenant_id,
            date_from=period_start,
            date_to=period_end,
            period_label=period_label,
            ai_health_score=health.ai_health_score,
            workflow_efficiency_score=health.workflow_efficiency_score,
            hallucination_rate=health.hallucination_rate,
            events_in_period=events_period,
            events_last_hour=events_period,
            events_last_24h=events_period,
            llm_completions_1h=llm_period,
            agent_executions_1h=agent_period,
            judge_executions_period=judge_period,
            judge_metrics=judge_metrics,
            judge_timings=judge_recent_to_timing_points(judge_metrics.recent),
            input_tokens_1h=input_tok,
            output_tokens_1h=output_tok,
            rag_retrievals_1h=rag_period,
            security_events_24h=security_period_count,
            security_events=security_events,
            token_prices=token_prices,
            costed_messages=costed_messages,
            total_cost_usd_24h=total_cost_period,
            events_by_type_1h=events_by_type,
            events_per_minute=per_minute,
            recent_events=recent,
            rag_retrieval_timings=_rows_to_timing_points(list(rag_timing_rows)),
            llm_execution_timings=_rows_to_timing_points(list(llm_timing_rows)),
            rag_llm_comparison=_build_rag_llm_comparison(
                list(rag_pair_rows),
                list(llm_pair_rows),
            ),
            latency_1h=latency_1h,
            pipeline_latency_1h=pipeline_latency_1h,
            prometheus=prometheus_tenant_snapshot(tenant_id),
            refresh_seconds=60,
            computed_at=now,
        )
