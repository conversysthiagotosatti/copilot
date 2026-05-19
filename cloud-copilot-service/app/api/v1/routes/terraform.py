from fastapi import APIRouter, Depends, Request

from app.api.deps import require_matching_tenant
from app.schemas.terraform import TerraformApplyRequest, TerraformPlanRequest, TerraformPlanResponse
from app.security.rbac import Permission, require_permissions
from app.tools.terraform_cli import TerraformCliTool
from app.tools.base import ToolContext
from app.utils.context import TenantContext

router = APIRouter(prefix="/terraform", tags=["terraform"])


@router.post("/plan", response_model=TerraformPlanResponse)
async def terraform_plan(
    body: TerraformPlanRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.terraform_write)),
) -> TerraformPlanResponse:
    require_matching_tenant(request, body.tenant_id)
    tool = TerraformCliTool()
    ctx = ToolContext(tenant_id=body.tenant_id)
    argv = ["terraform", "-chdir=" + body.working_directory, "plan", "-input=false", "-no-color"]
    result = await tool.invoke({"argv": argv, "cwd": None}, ctx)
    stdout = str(result.get("stdout", ""))
    stderr = str(result.get("stderr", ""))
    return TerraformPlanResponse(
        tenant_id=body.tenant_id,
        plan_stdout=stdout,
        plan_stderr=stderr or None,
        success=bool(result.get("ok")),
    )


@router.post("/apply", response_model=dict)
async def terraform_apply(
    body: TerraformApplyRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.terraform_write)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    tool = TerraformCliTool()
    ctx = ToolContext(tenant_id=body.tenant_id)
    argv = ["terraform", "-chdir=" + body.working_directory, "apply", "-input=false", "-no-color"]
    if body.auto_approve:
        argv.append("-auto-approve")
    return await tool.invoke({"argv": argv, "cwd": None}, ctx)
