"""Fine-tuning API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class FineTuneFeedbackRequest(BaseModel):
    cliente_id: int = Field(ge=1)
    user_prompt: str = Field(min_length=1)
    ideal_assistant: str = Field(min_length=1)
    system_prompt: str = ""
    rating: int | None = Field(default=None, ge=1, le=5)
    approved: bool = False


class FineTuneJobCreateRequest(BaseModel):
    cliente_id: int = Field(ge=1)
    base_model: str | None = None
    approved_only: bool = True
    suffix: str | None = Field(default=None, max_length=18)
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    auto_activate: bool = True


class FineTuneJobResponse(BaseModel):
    job_id: int
    openai_job_id: str | None = None
    status: str
    base_model: str
    examples_count: int
    fine_tuned_model: str | None = None
    training_file_id: str | None = None
    error_message: str | None = None


class FineTuneModelResponse(BaseModel):
    cliente_id: int
    fine_tuned_model: str | None = None
    enabled: bool = True


class FineTuneActivateRequest(BaseModel):
    cliente_id: int = Field(ge=1)
    fine_tuned_model: str = Field(min_length=3, max_length=256)
