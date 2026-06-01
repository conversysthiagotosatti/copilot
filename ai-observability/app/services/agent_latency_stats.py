"""Per-agent latency percentiles from agent.execution.* telemetry."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orm import TelemetryEventORM
from app.models.schemas import LatencyPercentiles
from app.services.latency_stats import (
    merge_percentiles,
    percentiles_from_prometheus_histogram,
)

AGENT_EVENT_TYPES = ("agent.execution.completed", "agent.execution.failed")


async def agent_latencies_by_name(
    db: AsyncSession,
    *,
    tenant_id: str,
    since: datetime,
    until: datetime | None = None,
) -> dict[str, LatencyPercentiles]:
    """Build P50/P95/P99 per agent name from telemetry + in-process Prometheus."""
    agent_expr = TelemetryEventORM.payload["agent"].astext
    lat_col = cast(TelemetryEventORM.payload["latency_ms"].astext, Float)
    base_filters: tuple = (
        TelemetryEventORM.tenant_id == tenant_id,
        TelemetryEventORM.created_at >= since,
        TelemetryEventORM.event_type.in_(AGENT_EVENT_TYPES),
        agent_expr.isnot(None),
        lat_col.isnot(None),
        lat_col > 0,
    )
    if until is not None:
        base_filters = (*base_filters, TelemetryEventORM.created_at <= until)

    rows = (
        await db.execute(
            select(agent_expr.label("agent"), func.count())
            .where(*base_filters)
            .group_by(agent_expr)
        )
    ).all()

    out: dict[str, LatencyPercentiles] = {}
    for row in rows:
        name = (row[0] or "").strip() or "unknown"
        agent_filters = (*base_filters, agent_expr == name)

        async def _pct(q: float) -> float | None:
            value = await db.scalar(
                select(func.percentile_cont(q).within_group(lat_col.asc()))
                .select_from(TelemetryEventORM)
                .where(*agent_filters)
            )
            return round(float(value), 2) if value is not None else None

        samples = int(row[1] or 0)
        if samples == 0:
            continue

        merged = merge_percentiles(
            LatencyPercentiles(
                p50_ms=await _pct(0.50),
                p95_ms=await _pct(0.95),
                p99_ms=await _pct(0.99),
                samples=samples,
            ),
            percentiles_from_prometheus_histogram(
                tenant_id,
                "ai_agent_latency_seconds",
                extra_labels={"agent": name},
            ),
        )
        if merged.samples or merged.p95_ms is not None:
            out[name] = merged
    return out
