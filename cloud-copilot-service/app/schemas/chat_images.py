"""Schemas for chat image attachments."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatImageInput(BaseModel):
    """Image pasted or uploaded with a chat message (base64 data URL or raw base64)."""

    data_url: str | None = Field(default=None, description="data:image/png;base64,...")
    base64: str | None = Field(default=None, description="Raw base64 without prefix")
    mime_type: str = Field(default="image/png", max_length=64)
    filename: str | None = Field(default=None, max_length=256)


class ChatImageValidation(BaseModel):
    index: int = 0
    pertinent: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str = ""
    summary: str = ""
    mime_type: str = "image/png"
    filename: str | None = None
    rejected: bool = False
    reject_reason: str | None = None
