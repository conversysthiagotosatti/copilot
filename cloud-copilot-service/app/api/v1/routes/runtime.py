"""Enterprise agent runtime API (LangGraph)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import require_matching_tenant
from app.runtime.executor import AgentRuntimeExecutor
from app.runtime.schemas import (
    ApprovalDecisionRequest,
    ApprovalRecordResponse,
    RuntimeExecuteRequest,
    RuntimeExecuteResponse,
)
from app.runtime.tasks import enqueue_runtime_workflow
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/runtime", tags=["agent-runtime"])

_executor: AgentRuntimeExecutor | None = None


def get_executor() -> AgentRuntimeExecutor:
    global _executor
    if _executor is None:
        _executor = AgentRuntimeExecutor()
    return _executor


@router.post("/execute", response_model=RuntimeExecuteResponse)
async def execute_runtime(
    body: RuntimeExecuteRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> RuntimeExecuteResponse:
    require_matching_tenant(request, body.tenant_id)
    if body.async_execution:
        job_id = enqueue_runtime_workflow(body)
        return RuntimeExecuteResponse(
            workflow_id=body.workflow_id or job_id,
            trace_id=job_id,
            status="queued",
            state={"async": True, "job_id": job_id},
        )
    return await get_executor().execute(body)


@router.post("/approvals/{approval_id}/decide", response_model=RuntimeExecuteResponse)
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> RuntimeExecuteResponse:
    require_matching_tenant(request, body.tenant_id)
    from app.repositories.postgres import get_session_factory
    from app.repositories.runtime_repo import RuntimeRepository

    factory = get_session_factory()
    async with factory() as session:
        repo = RuntimeRepository(session)
        apr = await repo.get_approval(approval_id)
        if not apr or apr.tenant_id != str(body.tenant_id):
            raise HTTPException(404, detail="Approval not found")
        workflow_id = apr.workflow_id

    try:
        return await get_executor().resume_after_approval(
            workflow_id=workflow_id,
            tenant_id=str(body.tenant_id),
            approved=body.approved,
            decided_by=body.decided_by,
        )
    except ValueError as e:
        raise HTTPException(400, detail=str(e)) from e


@router.get("/approvals/pending", response_model=list[ApprovalRecordResponse])
async def list_pending_approvals(
    tenant_id: UUID,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> list[ApprovalRecordResponse]:
    require_matching_tenant(request, tenant_id)
    from app.repositories.postgres import get_session_factory
    from app.repositories.runtime_repo import RuntimeRepository, ensure_runtime_tables

    factory = get_session_factory()
    async with factory() as session:
        await ensure_runtime_tables(session)
        repo = RuntimeRepository(session)
        rows = await repo.list_pending_approvals(str(tenant_id))
    return [
        ApprovalRecordResponse(
            approval_id=r.id,
            workflow_id=r.workflow_id,
            tenant_id=r.tenant_id,
            status=r.status,
            risk_level=r.risk_level,
            created_at=r.created_at.isoformat() if r.created_at else None,
        )
        for r in rows
    ]


@router.get("/workflows/{workflow_id}")
async def get_workflow_status(
    workflow_id: str,
    tenant_id: UUID,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> dict:
    require_matching_tenant(request, tenant_id)
    from app.repositories.postgres import get_session_factory
    from app.repositories.runtime_repo import RuntimeRepository

    factory = get_session_factory()
    async with factory() as session:
        repo = RuntimeRepository(session)
        wf = await repo.get_workflow(workflow_id)
    if not wf or wf.tenant_id != str(tenant_id):
        raise HTTPException(404, detail="Workflow not found")
    return {
        "workflow_id": wf.id,
        "status": wf.status,
        "trace_id": wf.trace_id,
        "state_snapshot": wf.state_snapshot,
    }
