"""Terraform-related API models."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TerraformPlanRequest(BaseModel):
    tenant_id: UUID
    working_directory: str = Field(min_length=1)
    variables: dict[str, Any] = Field(default_factory=dict)
    target_addrs: list[str] = Field(default_factory=list)


class TerraformPlanResponse(BaseModel):
    tenant_id: UUID
    plan_stdout: str
    plan_stderr: str | None = None
    success: bool


class TerraformApplyRequest(BaseModel):
    tenant_id: UUID
    working_directory: str = Field(min_length=1)
    auto_approve: bool = False
    variables: dict[str, Any] = Field(default_factory=dict)
