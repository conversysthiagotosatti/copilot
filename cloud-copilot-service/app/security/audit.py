"""Structured audit logging for security-sensitive actions."""

from typing import Any
from uuid import UUID

import structlog

from app.utils.context import tenant_context_var

_audit = structlog.get_logger("audit")


class AuditLogger:
    """Emit immutable audit records (forward to SIEM / Kafka in production)."""

    @staticmethod
    def record(
        action: str,
        *,
        tenant_id: UUID | None = None,
        subject: str | None = None,
        resource: str | None = None,
        outcome: str = "success",
        meta: dict[str, Any] | None = None,
    ) -> None:
        ctx = tenant_context_var.get()
        tid = tenant_id or (ctx.tenant_id if ctx else None)
        sub = subject or (ctx.subject if ctx else None)
        _audit.info(
            "audit",
            action=action,
            tenant_id=str(tid) if tid else None,
            subject=sub,
            resource=resource,
            outcome=outcome,
            meta=meta or {},
        )
