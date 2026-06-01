"""Schemas for chat document attachments (PDF, Word, TXT, Markdown)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatDocumentInput(BaseModel):
    """Document pasted or uploaded with a chat message (base64 data URL or raw base64)."""

    data_url: str | None = Field(
        default=None,
        description="data:application/pdf;base64,... ou data:text/plain;base64,...",
    )
    base64: str | None = Field(default=None, description="Raw base64 without prefix")
    filename: str = Field(min_length=1, max_length=512)
    mime_type: str | None = Field(default=None, max_length=128)


class ChatDocumentValidation(BaseModel):
    index: int = 0
    filename: str = ""
    extension: str = ""
    pertinent: bool = True
    extracted_chars: int = 0
    truncated: bool = False
    reason: str = ""
    rejected: bool = False
    reject_reason: str | None = None
