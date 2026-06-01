"""Aggregate LLM-as-Judge telemetry for the live dashboard."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Float, cast, func, select

from app.models.orm import TelemetryEventORM
from app.models.schemas import JudgeMetricsBlock, JudgeRecentRow, LatencyPercentiles
from app.services.dashboard_limits import LIVE_CONSULTATION_LIMIT

JUDGE_EVENT_TYPES = ("judge.execution.completed", "judge.execution.blocked")
_JUDGE_FETCH_BUFFER = LIVE_CONSULTATION_LIMIT * 40


def _float_payload(key: str):
    return cast(TelemetryEventORM.payload[key].astext, Float)


def _judge_preview(payload: dict, event_type: str) -> str:
    if not isinstance(payload, dict):
        return ""
    score = payload.get("final_score")
    risk = payload.get("hallucination_risk")
    grounded = payload.get("groundedness_score")
    blocked = payload.get("blocked")
    reasons = payload.get("block_reasons") or []
    parts: list[str] = []
    if score is not None:
        parts.append(f"score={float(score):.2f}")
    if grounded is not None:
        parts.append(f"ground={float(grounded):.2f}")
    if risk is not None:
        parts.append(f"halluc={float(risk):.2f}")
    if blocked:
        parts.append("BLOCKED")
    if payload.get("tenant_violation"):
        parts.append("tenant!")
    if payload.get("workflow_loop"):
        parts.append("loop!")
    if reasons:
        parts.append("; ".join(str(r) for r in reasons[:2]))
    label = "blocked" if "blocked" in event_type else "ok"
    return f"[Judge {label}] " + " · ".join(parts) if parts else f"[Judge {label}]"


def _dedupe_judge_rows_by_chat(rows: list, *, limit: int = LIVE_CONSULTATION_LIMIT) -> list:
    """Uma avaliacao Judge por chat (trace_id), mantendo a mais recente."""
    by_trace: dict[str, object] = {}
    no_trace: list = []
    for row in rows:
        tid = (getattr(row, "trace_id", None) or "").strip()
        if not tid:
            no_trace.append(row)
            continue
        prev = by_trace.get(tid)
        if prev is None or row.created_at > prev.created_at:
            by_trace[tid] = row

    ordered = sorted(by_trace.values(), key=lambda r: r.created_at, reverse=True)
    if len(ordered) < limit:
        for row in sorted(no_trace, key=lambda r: r.created_at, reverse=True):
            if len(ordered) >= limit:
                break
            ordered.append(row)
    return ordered[:limit]


async def _last_chat_trace_ids(
    db,
    *,
    tenant_ids: list[str],
    period_start: datetime,
    period_end: datetime,
    limit: int = LIVE_CONSULTATION_LIMIT,
) -> list[str]:
    """Trace IDs das ultimas N conclusoes LLM (1 chat ~= 1 trace)."""
    base = (
        TelemetryEventORM.tenant_id.in_(tenant_ids),
        TelemetryEventORM.created_at >= period_start,
        TelemetryEventORM.created_at <= period_end,
        TelemetryEventORM.event_type == "llm.execution.completed",
        TelemetryEventORM.trace_id.isnot(None),
        TelemetryEventORM.trace_id != "",
    )
    rows = (
        await db.execute(
            select(TelemetryEventORM.trace_id, TelemetryEventORM.created_at)
            .where(*base)
            .order_by(TelemetryEventORM.created_at.desc())
            .limit(limit * 8)
        )
    ).all()
    seen: list[str] = []
    for trace_id, _ in rows:
        tid = (trace_id or "").strip()
        if tid and tid not in seen:
            seen.append(tid)
        if len(seen) >= limit:
            break
    return seen


async def _fetch_judge_rows_for_last_chats(
    db,
    *,
    tenant_ids: list[str],
    period_start: datetime,
    period_end: datetime,
    limit: int = LIVE_CONSULTATION_LIMIT,
) -> list:
    judge_base = (
        TelemetryEventORM.tenant_id.in_(tenant_ids),
        TelemetryEventORM.created_at >= period_start,
        TelemetryEventORM.created_at <= period_end,
        TelemetryEventORM.event_type.in_(JUDGE_EVENT_TYPES),
    )

    chat_traces = await _last_chat_trace_ids(
        db,
        tenant_ids=tenant_ids,
        period_start=period_start,
        period_end=period_end,
        limit=limit,
    )

    if chat_traces:
        rows = (
            await db.execute(
                select(TelemetryEventORM)
                .where(*judge_base, TelemetryEventORM.trace_id.in_(chat_traces))
                .order_by(TelemetryEventORM.created_at.desc())
                .limit(_JUDGE_FETCH_BUFFER)
            )
        ).scalars().all()
        deduped = _dedupe_judge_rows_by_chat(list(rows), limit=limit)
        order = {tid: i for i, tid in enumerate(chat_traces)}
        deduped.sort(
            key=lambda r: order.get((r.trace_id or "").strip(), 999),
        )
        if deduped:
            return deduped

    fallback = (
        await db.execute(
            select(TelemetryEventORM)
            .where(*judge_base)
            .order_by(TelemetryEventORM.created_at.desc())
            .limit(_JUDGE_FETCH_BUFFER)
        )
    ).scalars().all()
    return _dedupe_judge_rows_by_chat(list(fallback), limit=limit)


async def aggregate_judge_metrics(
    db,
    *,
    tenant_ids: list[str],
    period_start: datetime,
    period_end: datetime,
) -> JudgeMetricsBlock:
    recent_rows_full = await _fetch_judge_rows_for_last_chats(
        db,
        tenant_ids=tenant_ids,
        period_start=period_start,
        period_end=period_end,
    )

    if not recent_rows_full:
        return JudgeMetricsBlock()

    total = len(recent_rows_full)
    blocks = 0
    escalated = 0
    tenant_violations = 0
    workflow_loops = 0
    final_scores: list[float] = []
    grounded_scores: list[float] = []
    halluc_risks: list[float] = []
    latencies: list[float] = []

    recent: list[JudgeRecentRow] = []
    for row in recent_rows_full:
        p = row.payload if isinstance(row.payload, dict) else {}
        if row.event_type == "judge.execution.blocked" or p.get("blocked"):
            blocks += 1
        if p.get("escalated"):
            escalated += 1
        if p.get("tenant_violation"):
            tenant_violations += 1
        if p.get("workflow_loop"):
            workflow_loops += 1
        for key, bucket in (
            ("final_score", final_scores),
            ("groundedness_score", grounded_scores),
            ("hallucination_risk", halluc_risks),
            ("latency_ms", latencies),
        ):
            if p.get(key) is not None:
                try:
                    bucket.append(float(p[key]))
                except (TypeError, ValueError):
                    pass
        preview = _judge_preview(p, row.event_type)
        if p.get("rag_usage_percent") is not None:
            preview += f" · RAG {float(p['rag_usage_percent']):.0f}%"
        recent.append(
            JudgeRecentRow(
                created_at=row.created_at,
                trace_id=row.trace_id,
                event_type=row.event_type,
                final_score=float(p["final_score"]) if p.get("final_score") is not None else None,
                hallucination_risk=float(p["hallucination_risk"])
                if p.get("hallucination_risk") is not None
                else None,
                groundedness_score=float(p["groundedness_score"])
                if p.get("groundedness_score") is not None
                else None,
                blocked=bool(p.get("blocked")) or row.event_type == "judge.execution.blocked",
                approved=bool(p.get("approved")),
                escalated=bool(p.get("escalated")),
                risk_level=str(p.get("risk_level") or "low"),
                latency_ms=float(p["latency_ms"]) if p.get("latency_ms") is not None else None,
                preview=preview[:200],
            )
        )

    approvals = max(0, total - blocks)
    fs = sum(final_scores) / len(final_scores) if final_scores else 0.0
    gs = sum(grounded_scores) / len(grounded_scores) if grounded_scores else 0.0
    hr = sum(halluc_risks) / len(halluc_risks) if halluc_risks else 0.0
    lat = sum(latencies) / len(latencies) if latencies else 0.0

    rag_usage_vals: list[float] = []
    retrieval_vals: list[float] = []
    for row in recent_rows_full:
        p = row.payload if isinstance(row.payload, dict) else {}
        if p.get("rag_usage_percent") is not None:
            try:
                rag_usage_vals.append(float(p["rag_usage_percent"]))
            except (TypeError, ValueError):
                pass
        if p.get("retrieval_quality") is not None:
            try:
                retrieval_vals.append(float(p["retrieval_quality"]))
            except (TypeError, ValueError):
                pass

    avg_rag_usage = round(sum(rag_usage_vals) / len(rag_usage_vals), 1) if rag_usage_vals else 0.0
    avg_retrieval_q = round(sum(retrieval_vals) / len(retrieval_vals), 3) if retrieval_vals else 0.0

    return JudgeMetricsBlock(
        executions_total=total,
        approvals_total=approvals,
        blocks_total=blocks,
        escalations_total=escalated,
        block_rate=round(blocks / total, 4) if total else 0.0,
        avg_final_score=round(float(fs or 0), 3),
        avg_groundedness_score=round(float(gs or 0), 3),
        avg_hallucination_risk=round(float(hr or 0), 4),
        avg_latency_ms=round(float(lat or 0), 1),
        tenant_violations=tenant_violations,
        workflow_loops_detected=workflow_loops,
        rag_usage_percent=avg_rag_usage,
        retrieval_quality=avg_retrieval_q,
        recent=recent,
    )


async def judge_latency_percentiles(
    db,
    *,
    tenant_id: str,
    period_start: datetime,
    period_end: datetime,
) -> LatencyPercentiles:
    from app.services.latency_stats import percentiles_from_telemetry

    return await percentiles_from_telemetry(
        db,
        tenant_id=tenant_id,
        since=period_start,
        until=period_end,
        event_type="judge.execution.completed",
        payload_key="latency_ms",
    )


async def judge_hallucination_rate_from_telemetry(
    db,
    *,
    tenant_ids: list[str],
    period_start: datetime,
    period_end: datetime,
) -> float | None:
    """Media de hallucination_risk nas ultimas N consultas (chats) com Judge."""
    rows = await _fetch_judge_rows_for_last_chats(
        db,
        tenant_ids=tenant_ids,
        period_start=period_start,
        period_end=period_end,
    )
    if not rows:
        return None
    vals: list[float] = []
    for row in rows:
        p = row.payload if isinstance(row.payload, dict) else {}
        if p.get("hallucination_risk") is not None:
            try:
                vals.append(float(p["hallucination_risk"]))
            except (TypeError, ValueError):
                pass
    if not vals:
        return None
    return round(sum(vals) / len(vals), 4)


def judge_recent_to_timing_points(recent: list[JudgeRecentRow]) -> list:
    """Pontos de latencia Judge alinhados aos ultimos chats (para grafico)."""
    from app.models.schemas import EventTimingPoint

    out: list[EventTimingPoint] = []
    for row in recent[:LIVE_CONSULTATION_LIMIT]:
        if row.latency_ms is None or row.latency_ms <= 0:
            continue
        out.append(
            EventTimingPoint(
                created_at=row.created_at,
                processing_ms=float(row.latency_ms),
                trace_id=(row.trace_id or "")[:24] or None,
            )
        )
    return out
