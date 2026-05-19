"""Kafka event schemas (contracts for platform consumers)."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CopilotEventType(StrEnum):
    chat_message = "chat.message.completed"
    terraform_plan = "terraform.plan"
    rag_ingest = "rag.ingest"
    rag_cache_invalidate = "rag.cache.invalidate"
    audit = "security.audit"


class CopilotEventEnvelope(BaseModel):
    event_id: str = Field(min_length=8)
    event_type: CopilotEventType
    tenant_id: UUID
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)
