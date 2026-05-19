"""Domain models (application core, framework-agnostic)."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class TenantContextDomain:
    tenant_id: UUID
    subject: str | None = None
    roles: tuple[str, ...] = ()


@dataclass(slots=True)
class ChatRequestDomain:
    tenant_id: UUID
    session_id: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)
    use_rag: bool = True
    model: str | None = None
