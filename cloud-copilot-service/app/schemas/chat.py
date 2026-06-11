"""Chat request/response schemas."""

from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.chat_documents import ChatDocumentInput, ChatDocumentValidation
from app.schemas.chat_images import ChatImageInput, ChatImageValidation


class ChatRole(StrEnum):
    system = "system"
    user = "user"
    assistant = "assistant"
    tool = "tool"


class ChatMessage(BaseModel):
    role: ChatRole
    content: str
    name: str | None = None


class ChatRequest(BaseModel):
    tenant_id: UUID
    session_id: str = Field(min_length=1, max_length=256)
    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float | None = Field(default=0.2, ge=0, le=2)
    use_rag: bool = True
    openai_api_key: str | None = Field(default=None, min_length=8, max_length=512)
    metadata: dict[str, Any] = Field(default_factory=dict)
    images: list[ChatImageInput] = Field(
        default_factory=list,
        description="Imagens coladas/anexadas (validadas para contexto cloud/marketplace).",
    )
    documents: list[ChatDocumentInput] = Field(
        default_factory=list,
        description="PDF, Word, TXT, Markdown — texto extraído e enviado ao prompt.",
    )


class ChatResponse(BaseModel):
    tenant_id: UUID
    session_id: str
    reply: str
    model_used: str | None = None
    citations: list[str] = Field(default_factory=list)
    gated_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    intent: dict[str, Any] | None = Field(
        default=None,
        description="Intent layer routing decision (intent, requires_rag, security_risk, …)",
    )
    image_validations: list[ChatImageValidation] = Field(default_factory=list)
    document_validations: list[ChatDocumentValidation] = Field(default_factory=list)
    credit: dict[str, Any] | None = Field(
        default=None,
        description="Fluxo do agente de crédito (confirmação, resultado, UI).",
    )
    credit_ui: dict[str, Any] | None = Field(
        default=None,
        description="Botões de confirmação/cancelamento de crédito (quando pendente).",
    )
    machine: dict[str, Any] | None = Field(
        default=None,
        description="Fluxo do agente de controle de máquinas (power/SSH).",
    )
    machine_ui: dict[str, Any] | None = Field(
        default=None,
        description="Botões de confirmação/cancelamento de operação em VM.",
    )
    product_ui: dict[str, Any] | None = Field(
        default=None,
        description="Botões para adquirir produtos sugeridos (adiciona à cesta do cliente).",
    )
    judge: dict[str, Any] | None = Field(
        default=None,
        description="Resultado da Judge Layer (governança, groundedness, security, decisão).",
    )


class ChatCompletionChunk(BaseModel):
    delta: str
    done: bool = False
