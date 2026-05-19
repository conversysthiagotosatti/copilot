from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.models.orm import SecurityEventORM
from app.models.schemas import SecurityEventRow, SecurityScanRequest
from app.repositories.postgres import get_session_factory
from app.security.detectors import SecurityDetector
from app.services.ingestion import TelemetryIngestionService, finding_to_orm
from app.telemetry.context import TelemetryContext, set_context

router = APIRouter()
_detector = SecurityDetector()
_ingest = TelemetryIngestionService()


@router.post("/scan")
async def scan_prompt(body: SecurityScanRequest):
    set_context(TelemetryContext(tenant_id=body.tenant_id, trace_id=body.trace_id, user_id=body.user_id))
    findings = _detector.analyze_prompt(
        body.prompt,
        tenant_id=body.tenant_id,
        trace_id=body.trace_id,
        user_id=body.user_id,
    )
    for f in findings:
        env = _detector.to_envelope(f)
        await _ingest._persist(env)
        await _ingest._persist_security(finding_to_orm(f, body.tenant_id, body.trace_id))
    return {"findings": [f.__dict__ for f in findings]}


@router.get("/events", response_model=list[SecurityEventRow])
async def list_security_events(
    tenant_id: str = Query(...),
    hours: int = Query(24, ge=1, le=720),
    limit: int = Query(50, ge=1, le=200),
):
    set_context(TelemetryContext(tenant_id=tenant_id, trace_id="security-list"))
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    factory = get_session_factory()
    async with factory() as db:
        rows = (
            await db.execute(
                select(SecurityEventORM)
                .where(
                    SecurityEventORM.tenant_id == tenant_id,
                    SecurityEventORM.created_at >= since,
                )
                .order_by(SecurityEventORM.created_at.desc())
                .limit(limit)
            )
        ).scalars().all()
    return [
        SecurityEventRow(
            event=r.event,
            severity=r.severity,
            trace_id=r.trace_id,
            detail=(r.detail or "")[:500],
            created_at=r.created_at,
        )
        for r in rows
    ]
