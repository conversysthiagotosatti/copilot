from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.deps import require_matching_tenant
from app.schemas.tenant import TenantConfigResponse, TenantConfigUpdate
from app.security.rbac import Permission, require_permissions
from app.services.tenant_config_engine import TenantConfigEngine
from app.utils.context import TenantContext

router = APIRouter(prefix="/tenant-config", tags=["tenant"])
_engine = TenantConfigEngine()
_store: dict[UUID, dict] = {}


@router.get("/{tenant_id}", response_model=TenantConfigResponse)
async def get_tenant_config(
    tenant_id: str,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin, Permission.chat_read)),
) -> TenantConfigResponse:
    tid = UUID(tenant_id)
    require_matching_tenant(request, tid)
    row = _store.get(tid, {})
    data = _engine.to_api_dict(tid, row.get("display_name"), row.get("settings", {}))
    return TenantConfigResponse(**data)


@router.put("/", response_model=TenantConfigResponse)
async def update_tenant_config(
    body: TenantConfigUpdate,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin)),
) -> TenantConfigResponse:
    require_matching_tenant(request, body.tenant_id)
    _store[body.tenant_id] = {
        "display_name": body.display_name,
        "settings": body.settings,
    }
    data = _engine.to_api_dict(body.tenant_id, body.display_name, body.settings)
    return TenantConfigResponse(**data)