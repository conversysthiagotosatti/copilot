"""Tenant configuration API models."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TenantConfigUpdate(BaseModel):
    tenant_id: UUID
    display_name: str | None = Field(default=None, max_length=256)
    settings: dict[str, Any] = Field(default_factory=dict)


class TenantConfigResponse(BaseModel):
    tenant_id: UUID
    display_name: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    rag_collection: str | None = None
