from fastapi import APIRouter

from app.models.schemas import (
    AgentMetricsIngest,
    LlmMetricsIngest,
    RagMetricsIngest,
    TelemetryIngestRequest,
    ToolMetricsIngest,
    WorkflowMetricsIngest,
)
from app.services.ingestion import TelemetryIngestionService
from app.telemetry.context import TelemetryContext, set_context

router = APIRouter()
_svc = TelemetryIngestionService()


def _bind_context_from_body(tenant_id: str, trace_id: str, **kwargs) -> None:
    set_context(
        TelemetryContext(
            tenant_id=tenant_id,
            trace_id=trace_id,
            user_id=kwargs.get("user_id"),
            workflow_id=kwargs.get("workflow_id"),
            session_id=kwargs.get("session_id"),
        )
    )


@router.post("/ingest")
async def ingest_event(body: TelemetryIngestRequest):
    _bind_context_from_body(body.tenant_id, body.trace_id, workflow_id=body.workflow_id, session_id=body.session_id)
    return await _svc.ingest(body)


@router.post("/llm")
async def ingest_llm(body: LlmMetricsIngest):
    _bind_context_from_body(
        body.tenant_id, body.trace_id, user_id=body.user_id, workflow_id=body.workflow_id, session_id=body.session_id
    )
    return await _svc.ingest_llm(body)


@router.post("/rag")
async def ingest_rag(body: RagMetricsIngest):
    _bind_context_from_body(body.tenant_id, body.trace_id, workflow_id=body.workflow_id, session_id=body.session_id)
    return await _svc.ingest_rag(body)


@router.post("/tools")
async def ingest_tool(body: ToolMetricsIngest):
    _bind_context_from_body(body.tenant_id, body.trace_id, workflow_id=body.workflow_id)
    return await _svc.ingest_tool(body)


@router.post("/agents")
async def ingest_agent(body: AgentMetricsIngest):
    _bind_context_from_body(
        body.tenant_id,
        body.trace_id,
        user_id=body.user_id,
        workflow_id=body.workflow_id,
        session_id=body.session_id,
    )
    return await _svc.ingest_agent(body)


@router.post("/workflows")
async def ingest_workflow(body: WorkflowMetricsIngest):
    _bind_context_from_body(body.tenant_id, body.trace_id, workflow_id=body.workflow_id)
    return await _svc.ingest_workflow(body)
