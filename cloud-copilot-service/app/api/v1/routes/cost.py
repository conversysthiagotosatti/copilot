from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import require_matching_tenant
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/cost", tags=["cost"])


class CostQuery(BaseModel):
    tenant_id: UUID
    window_days: int = Field(default=30, ge=1, le=366)


@router.post("/summary")
async def cost_summary(
    body: CostQuery,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.cost_read)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    return {
        "tenant_id": str(body.tenant_id),
        "currency": "BRL",
        "window_days": body.window_days,
        "total": 0.0,
        "series": [],
        "note": "Integrar com finops data lake / CSP billing export.",
    }
