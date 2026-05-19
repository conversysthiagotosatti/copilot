"""Context variables for request-scoped tenant and correlation."""

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class TenantContext:
    """Resolved tenant identity for the current request."""

    tenant_id: UUID
    user_id: str | None = None
    subject: str | None = None
    roles: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    claims: dict[str, Any] | None = None


tenant_context_var: ContextVar[TenantContext | None] = ContextVar("tenant_context", default=None)
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_current_tenant() -> TenantContext:
    ctx = tenant_context_var.get()
    if ctx is None:
        raise RuntimeError("Tenant context is not set for this request")
    return ctx


def get_optional_tenant() -> TenantContext | None:
    return tenant_context_var.get()
