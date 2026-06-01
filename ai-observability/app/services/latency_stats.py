"""Latency percentile computation from telemetry DB and Prometheus histograms."""

from __future__ import annotations

from datetime import datetime

from prometheus_client import REGISTRY
from sqlalchemy import Float, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orm import TelemetryEventORM
from app.models.schemas import LatencyPercentiles


def _empty_percentiles() -> LatencyPercentiles:
    return LatencyPercentiles()


async def percentiles_from_telemetry(
    db: AsyncSession,
    *,
    tenant_id: str,
    since: datetime,
    until: datetime | None = None,
    event_type: str,
    payload_key: str,
) -> LatencyPercentiles:
    lat = cast(TelemetryEventORM.payload[payload_key].astext, Float)
    filters: tuple = (
        TelemetryEventORM.tenant_id == tenant_id,
        TelemetryEventORM.event_type == event_type,
        TelemetryEventORM.created_at >= since,
        lat.isnot(None),
        lat > 0,
    )
    if until is not None:
        filters = (*filters, TelemetryEventORM.created_at <= until)

    samples = int(await db.scalar(select(func.count()).select_from(TelemetryEventORM).where(*filters)) or 0)
    if samples == 0:
        return _empty_percentiles()

    async def _pct(q: float) -> float | None:
        value = await db.scalar(
            select(func.percentile_cont(q).within_group(lat.asc())).select_from(TelemetryEventORM).where(*filters)
        )
        return round(float(value), 2) if value is not None else None

    return LatencyPercentiles(
        p50_ms=await _pct(0.50),
        p95_ms=await _pct(0.95),
        p99_ms=await _pct(0.99),
        samples=samples,
    )


def _histogram_quantile(quantile: float, buckets: list[tuple[float, float]], total: float) -> float | None:
    if total <= 0 or not buckets:
        return None
    buckets = sorted(buckets, key=lambda x: x[0])
    rank = quantile * total
    prev_bound = 0.0
    prev_count = 0.0
    for upper, cumulative in buckets:
        if cumulative >= rank:
            if cumulative == prev_count:
                return upper
            fraction = (rank - prev_count) / (cumulative - prev_count)
            return prev_bound + fraction * (upper - prev_bound)
        prev_bound = upper
        prev_count = cumulative
    return buckets[-1][0] if buckets else None


def percentiles_from_prometheus_histogram(
    tenant_id: str,
    metric_base: str,
    *,
    extra_labels: dict[str, str] | None = None,
) -> LatencyPercentiles:
    """Read in-process Prometheus histogram buckets (values in seconds)."""
    buckets: list[tuple[float, float]] = []
    total = 0.0
    for family in REGISTRY.collect():
        if family.name != metric_base:
            continue
        for sample in family.samples:
            labels = sample.labels
            if labels.get("tenant_id") != tenant_id:
                continue
            if extra_labels and any(labels.get(k) != v for k, v in extra_labels.items()):
                continue
            if sample.name.endswith("_bucket"):
                le = labels.get("le")
                if le is None:
                    continue
                upper = float("inf") if le == "+Inf" else float(le)
                buckets.append((upper, float(sample.value)))
            elif sample.name.endswith("_count"):
                total = float(sample.value)

    if total <= 0:
        return _empty_percentiles()

    def to_ms(seconds: float | None) -> float | None:
        return round(seconds * 1000.0, 2) if seconds is not None else None

    return LatencyPercentiles(
        p50_ms=to_ms(_histogram_quantile(0.50, buckets, total)),
        p95_ms=to_ms(_histogram_quantile(0.95, buckets, total)),
        p99_ms=to_ms(_histogram_quantile(0.99, buckets, total)),
        samples=int(total),
    )


def percentiles_from_values(values: list[float]) -> LatencyPercentiles:
    clean = sorted(v for v in values if v is not None and v >= 0)
    n = len(clean)
    if n == 0:
        return _empty_percentiles()

    def _pct(q: float) -> float:
        if n == 1:
            return round(clean[0], 2)
        idx = min(n - 1, int(q * (n - 1)))
        return round(clean[idx], 2)

    return LatencyPercentiles(
        p50_ms=_pct(0.50),
        p95_ms=_pct(0.95),
        p99_ms=_pct(0.99),
        samples=n,
    )


async def pipeline_latency_from_telemetry(
    db: AsyncSession,
    *,
    tenant_id: str,
    since: datetime,
    until: datetime | None = None,
    period_label: str = "",
    consultation_limit: int | None = None,
) -> "PipelineLatencyBlock":
    from app.models.schemas import PipelineLatencyBlock, PipelinePhaseMetric

    lat_e2e = cast(TelemetryEventORM.payload["end_to_end_latency_ms"].astext, Float)
    lat_legacy = cast(TelemetryEventORM.payload["latency_ms"].astext, Float)
    lat_rag = cast(TelemetryEventORM.payload["rag_latency_ms"].astext, Float)
    lat_llm = cast(TelemetryEventORM.payload["llm_latency_ms"].astext, Float)

    base_filters: tuple = (
        TelemetryEventORM.tenant_id == tenant_id,
        TelemetryEventORM.event_type == "llm.execution.completed",
        TelemetryEventORM.created_at >= since,
    )
    if until is not None:
        base_filters = (*base_filters, TelemetryEventORM.created_at <= until)

    stmt = (
        select(lat_e2e, lat_legacy, lat_rag, lat_llm)
        .where(*base_filters)
        .order_by(TelemetryEventORM.created_at.desc())
    )
    if consultation_limit is not None and consultation_limit > 0:
        stmt = stmt.limit(consultation_limit)
    else:
        stmt = stmt.limit(8000)
    rows = (await db.execute(stmt)).all()

    rag_vals: list[float] = []
    llm_vals: list[float] = []
    overhead_vals: list[float] = []

    for e2e_raw, legacy_raw, rag_raw, llm_raw in rows:
        e2e = float(e2e_raw) if e2e_raw is not None else (float(legacy_raw) if legacy_raw is not None else None)
        if e2e is None or e2e <= 0:
            continue
        rag = float(rag_raw) if rag_raw is not None and float(rag_raw) > 0 else 0.0
        llm = float(llm_raw) if llm_raw is not None and float(llm_raw) > 0 else 0.0
        if llm <= 0 and legacy_raw is not None:
            llm = float(legacy_raw)
        if rag > 0:
            rag_vals.append(rag)
        if llm > 0:
            llm_vals.append(llm)
        overhead_vals.append(max(0.0, e2e - rag - llm))

    rag_stats = percentiles_from_values(rag_vals)
    if rag_stats.samples == 0:
        rag_stats = await percentiles_from_telemetry(
            db,
            tenant_id=tenant_id,
            since=since,
            until=until,
            event_type="rag.retrieval.completed",
            payload_key="retrieval_latency_ms",
        )

    llm_stats = percentiles_from_values(llm_vals)
    if llm_stats.samples == 0:
        llm_stats = await percentiles_from_telemetry(
            db,
            tenant_id=tenant_id,
            since=since,
            until=until,
            event_type="llm.execution.completed",
            payload_key="llm_latency_ms",
        )

    overhead_stats = percentiles_from_values(overhead_vals)
    tool_stats = await percentiles_from_telemetry(
        db,
        tenant_id=tenant_id,
        since=since,
        until=until,
        event_type="tool.execution.completed",
        payload_key="latency_ms",
    )

    phases = [
        PipelinePhaseMetric(
            phase="rag",
            label="1. RAG (recuperacao)",
            p50_ms=rag_stats.p50_ms,
            p95_ms=rag_stats.p95_ms,
            p99_ms=rag_stats.p99_ms,
            samples=rag_stats.samples,
            color="#2dd4bf",
        ),
        PipelinePhaseMetric(
            phase="llm",
            label="2. LLM (geracao)",
            p50_ms=llm_stats.p50_ms,
            p95_ms=llm_stats.p95_ms,
            p99_ms=llm_stats.p99_ms,
            samples=llm_stats.samples,
            color="#3d8bfd",
        ),
        PipelinePhaseMetric(
            phase="overhead",
            label="3. Persistencia e telemetria",
            p50_ms=overhead_stats.p50_ms,
            p95_ms=overhead_stats.p95_ms,
            p99_ms=overhead_stats.p99_ms,
            samples=overhead_stats.samples,
            color="#f5a524",
        ),
    ]
    if tool_stats.samples > 0:
        phases.append(
            PipelinePhaseMetric(
                phase="tool",
                label="4. Ferramentas (APIs)",
                p50_ms=tool_stats.p50_ms,
                p95_ms=tool_stats.p95_ms,
                p99_ms=tool_stats.p99_ms,
                samples=tool_stats.samples,
                color="#a78bfa",
            )
        )

    total_p50 = sum(p.p50_ms or 0 for p in phases if p.p50_ms is not None) or None
    total_p95 = sum(p.p95_ms or 0 for p in phases if p.p95_ms is not None) or None

    note = f"Mediana (P50) por fase — {period_label}" if period_label else "Mediana (P50) por fase no periodo selecionado"
    return PipelineLatencyBlock(
        phases=phases,
        total_p50_ms=round(total_p50, 2) if total_p50 else None,
        total_p95_ms=round(total_p95, 2) if total_p95 else None,
        metric_note=note,
    )


def merge_percentiles(*sources: LatencyPercentiles) -> LatencyPercentiles:
    """Prefer the first source with enough samples; otherwise any with data."""
    if not sources:
        return _empty_percentiles()
    for stats in sources:
        if stats.samples >= 3:
            return stats
    for stats in sources:
        if stats.samples > 0:
            return stats
    return sources[0]
