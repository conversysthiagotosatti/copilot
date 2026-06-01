"""API schemas for agent runtime."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class RuntimeExecuteRequest(BaseModel):
    tenant_id: UUID
    user_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    task: str = Field(min_length=1)
    workflow_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    async_execution: bool = Field(
        default=False,
        description="Enqueue via Celery when enabled",
    )


class RuntimeExecuteResponse(BaseModel):
    workflow_id: str
    trace_id: str
    status: str
    blocked: bool = False
    awaiting_approval: bool = False
    approval_id: str | None = None
    response: str | None = None
    state: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionRequest(BaseModel):
    tenant_id: UUID
    approved: bool
    decided_by: str = Field(min_length=1)
    comment: str | None = None


class ApprovalRecordResponse(BaseModel):
    approval_id: str
    workflow_id: str
    tenant_id: str
    status: str
    risk_level: str
    created_at: str | None = None
