"""Role-based access control helpers."""

from collections.abc import Iterable
from enum import StrEnum

from fastapi import HTTPException, Request, status

from app.utils.context import TenantContext, get_current_tenant, get_optional_tenant


class Permission(StrEnum):
    chat_write = "chat:write"
    chat_read = "chat:read"
    terraform_write = "terraform:write"
    rag_write = "rag:write"
    rag_read = "rag:read"
    tenant_admin = "tenant:admin"
    cost_read = "cost:read"


def _has_permission(
    user_roles: Iterable[str],
    user_permissions: Iterable[str],
    required: Iterable[Permission],
) -> bool:
    required_set = {p.value for p in required}
    roles = set(user_roles)
    perms = set(user_permissions)
    if "admin" in roles or "*" in roles or "*" in perms:
        return True
    if Permission.tenant_admin.value in perms or "tenant:admin" in perms:
        return True
    if required_set & perms:
        return True
    # legacy: role names matching permission suffix
    return bool(required_set & roles)


def require_permissions(*needed: Permission):
    """FastAPI dependency enforcing JWT-derived roles (claim: roles)."""

    async def _dep(request: Request) -> TenantContext:
        tenant = get_optional_tenant() or getattr(request.state, "tenant_context", None)
        if tenant is None:
            try:
                tenant = get_current_tenant()
            except RuntimeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Contexto de tenant indisponivel.",
                ) from exc
        if not _has_permission(tenant.roles, tenant.permissions, needed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permissão insuficiente para esta operação.",
            )
        return tenant

    return _dep
