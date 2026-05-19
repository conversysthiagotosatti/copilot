from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.models.report_schemas import BusinessReport
from app.models.schemas import LiveDashboardResponse
from app.config.settings import get_settings
from app.services.analytics import AnalyticsService
from app.services.marketplace_sync import MarketplaceSyncService
from app.services.pdf_reports import report_to_pdf
from app.services.report_builder import build_report
from app.telemetry.context import TelemetryContext, set_context

router = APIRouter()
_svc = AnalyticsService()
_sync = MarketplaceSyncService()


@router.get("/tenant/{tenant_id}/health")
async def tenant_health(tenant_id: str):
    set_context(TelemetryContext(tenant_id=tenant_id, trace_id="analytics"))
    return await _svc.tenant_health(tenant_id)


@router.get("/dashboard/summary")
async def dashboard_summary(
    tenant_id: str = Query(...),
):
    set_context(TelemetryContext(tenant_id=tenant_id, trace_id="dashboard"))
    health = await _svc.tenant_health(tenant_id)
    return {
        "tenant_id": tenant_id,
        "ai_health_score": health.ai_health_score,
        "workflow_efficiency_score": health.workflow_efficiency_score,
        "hallucination_rate": health.hallucination_rate,
    }


@router.get("/tenants")
async def list_tenants():
    tenants = await _sync.list_tenants()
    default = get_settings().default_tenant_id
    return {"tenants": tenants, "default": default if default in tenants else (tenants[0] if tenants else "1")}


@router.post("/sync")
async def sync_marketplace(
    tenant_id: str = Query(..., description="Tenant ID (cliente_id)"),
    hours: int | None = Query(None, ge=1, le=720),
):
    set_context(TelemetryContext(tenant_id=tenant_id, trace_id="sync"))
    synced = await _sync.sync_tenant(tenant_id, hours=hours)
    return {"tenant_id": tenant_id, "synced": synced}


@router.get("/live", response_model=LiveDashboardResponse)
async def live_dashboard(
    tenant_id: str | None = Query(None, description="Tenant ID (cliente_id)"),
    days: int = Query(7, ge=1, le=90, description="Ultimos N dias (padrao 7) se from/to omitidos"),
    date_from: date | datetime | None = Query(None, alias="from", description="Inicio do periodo (ISO)"),
    date_to: date | datetime | None = Query(None, alias="to", description="Fim do periodo (ISO)"),
):
    tid = tenant_id or get_settings().default_tenant_id
    set_context(TelemetryContext(tenant_id=tid, trace_id="live-dashboard"))
    return await _svc.live_dashboard(tid, days=days, date_from=date_from, date_to=date_to)


_REPORT_TYPES = {
    "executive": "executive",
    "executivo": "executive",
    "managerial": "managerial",
    "gerencial": "managerial",
    "operational": "operational",
    "operacional": "operational",
}


def _normalize_report_type(report_type: str) -> str:
    key = report_type.lower().strip()
    if key not in _REPORT_TYPES:
        raise HTTPException(404, detail=f"Tipo de relatório desconhecido: {report_type}")
    return _REPORT_TYPES[key]


@router.get("/reports/{report_type}", response_model=BusinessReport)
async def get_report(
    report_type: str,
    tenant_id: str | None = Query(None),
    days: int = Query(7, ge=1, le=90),
    date_from: date | datetime | None = Query(None, alias="from"),
    date_to: date | datetime | None = Query(None, alias="to"),
    scope: str | None = Query(
        None,
        description="tenant | all — executivo usa all por padrão",
    ),
):
    tid = tenant_id or get_settings().default_tenant_id
    set_context(TelemetryContext(tenant_id=tid, trace_id=f"report-{report_type}"))
    norm = _normalize_report_type(report_type)
    try:
        return await build_report(
            norm,
            tenant_id=tid,
            days=days,
            date_from=date_from,
            date_to=date_to,
            scope=scope,
        )
    except ValueError as e:
        raise HTTPException(400, detail=str(e)) from e


@router.get("/reports/{report_type}/pdf")
async def get_report_pdf(
    report_type: str,
    tenant_id: str | None = Query(None),
    days: int = Query(7, ge=1, le=90),
    date_from: date | datetime | None = Query(None, alias="from"),
    date_to: date | datetime | None = Query(None, alias="to"),
    scope: str | None = Query(None),
):
    tid = tenant_id or get_settings().default_tenant_id
    set_context(TelemetryContext(tenant_id=tid, trace_id=f"report-pdf-{report_type}"))
    norm = _normalize_report_type(report_type)
    try:
        report = await build_report(
            norm,
            tenant_id=tid,
            days=days,
            date_from=date_from,
            date_to=date_to,
            scope=scope,
        )
    except ValueError as e:
        raise HTTPException(400, detail=str(e)) from e
    pdf = report_to_pdf(report)
    filename = f"relatorio-{norm}-{tid or 'all'}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
