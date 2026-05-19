from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import require_matching_tenant
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext
from app.workflows.cloud_graph import build_cloud_graph

router = APIRouter(prefix="/analysis", tags=["analysis"])


class AnalysisRequest(BaseModel):
    tenant_id: UUID
    session_id: str = Field(min_length=1)
    task: str = Field(min_length=1)


@router.post("/workflow")
async def run_cloud_analysis(
    body: AnalysisRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    graph = build_cloud_graph().compile()
    state = await graph.ainvoke(
        {
            "tenant_id": str(body.tenant_id),
            "session_id": body.session_id,
            "task": body.task,
            "artifacts": [],
        }
    )
    return {"tenant_id": str(body.tenant_id), "state": state}
