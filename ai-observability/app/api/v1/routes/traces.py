"""Trace query API (PostgreSQL-backed)."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.models.orm import TelemetryEventORM
from app.repositories.postgres import get_session_factory
from app.telemetry.context import TelemetryContext, assert_tenant_access, set_context

router = APIRouter()


@router.get("/{trace_id}")
async def get_trace(trace_id: str, tenant_id: str = Query(...)):
    set_context(TelemetryContext(tenant_id=tenant_id, trace_id=trace_id))
    assert_tenant_access(tenant_id)
    factory = get_session_factory()
    async with factory() as db:
        stmt = (
            select(TelemetryEventORM)
            .where(
                TelemetryEventORM.trace_id == trace_id,
                TelemetryEventORM.tenant_id == tenant_id,
            )
            .order_by(TelemetryEventORM.created_at)
        )
        rows = (await db.execute(stmt)).scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Trace not found")
    return {
        "trace_id": trace_id,
        "tenant_id": tenant_id,
        "events": [
            {
                "event_type": r.event_type,
                "severity": r.severity,
                "timestamp": r.created_at.isoformat(),
                "payload": r.payload,
            }
            for r in rows
        ],
    }
