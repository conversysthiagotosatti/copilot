from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import require_matching_tenant
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/provisioning", tags=["provisioning"])


class ProvisionRequest(BaseModel):
    tenant_id: UUID
    blueprint_id: str = Field(min_length=1)
    parameters: dict = Field(default_factory=dict)


@router.post("/runs")
async def start_provisioning_run(
    body: ProvisionRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.terraform_write)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    return {
        "tenant_id": str(body.tenant_id),
        "run_id": "stub-run",
        "status": "queued",
        "blueprint_id": body.blueprint_id,
    }
