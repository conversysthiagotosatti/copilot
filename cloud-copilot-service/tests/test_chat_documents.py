"""Tests for chat document attachment extraction."""

from __future__ import annotations

import base64

from app.schemas.chat import ChatMessage, ChatRequest, ChatRole
from app.schemas.chat_documents import ChatDocumentInput
from app.services.document_context import (
    build_document_context_block,
    prepare_documents_for_chat,
)


def test_prepare_txt_document() -> None:
    content = b"Requisito 1: API REST\nRequisito 2: autenticacao OAuth"
    req = ChatRequest(
        tenant_id="00000000-0000-0000-0000-000000000001",
        session_id="sess-1",
        messages=[ChatMessage(role=ChatRole.user, content="Resuma o escopo")],
        documents=[
            ChatDocumentInput(
                base64=base64.b64encode(content).decode(),
                filename="especificacao.txt",
            )
        ],
    )
    prepared = prepare_documents_for_chat(req, "Resuma o escopo")
    assert len(prepared) == 1
    assert prepared[0].validation.pertinent
    assert not prepared[0].validation.rejected
    assert "Requisito 1" in prepared[0].text
    block = build_document_context_block(prepared)
    assert "DOCUMENTOS_ANEXADOS" in block
    assert "especificacao.txt" in block
