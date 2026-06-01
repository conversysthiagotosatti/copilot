"""Extract and attach project documents (PDF, Word, TXT, MD) to chat prompts."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.document_extraction import (
    extract_document_bytes,
    is_supported_document,
    resolve_extension,
)
from app.schemas.chat import ChatRequest
from app.schemas.chat_documents import ChatDocumentInput, ChatDocumentValidation

logger = get_logger(__name__)

_DATA_URL_RE = re.compile(
    r"^data:([\w/+.-]+);base64,(.+)$",
    re.I | re.DOTALL,
)


@dataclass(slots=True)
class PreparedDocument:
    index: int
    filename: str
    extension: str
    text: str
    validation: ChatDocumentValidation


def collect_documents_from_request(req: ChatRequest) -> list[ChatDocumentInput]:
    out: list[ChatDocumentInput] = list(req.documents or [])
    meta_docs = req.metadata.get("documents") if isinstance(req.metadata, dict) else None
    if isinstance(meta_docs, list):
        for item in meta_docs:
            if isinstance(item, dict):
                try:
                    out.append(ChatDocumentInput.model_validate(item))
                except Exception:
                    continue
    s = get_settings()
    return out[: int(getattr(s, "chat_document_max_count", 3))]


def _decode_document(inp: ChatDocumentInput, settings: Settings) -> tuple[bytes, str, str] | None:
    filename = (inp.filename or "document.bin").strip()
    mime = (inp.mime_type or "").strip().lower() or None
    b64: str | None = None

    if inp.data_url:
        m = _DATA_URL_RE.match(inp.data_url.strip())
        if m:
            mime = m.group(1).lower().split(";")[0]
            b64 = m.group(2).strip()
    if not b64 and inp.base64:
        b64 = inp.base64.strip()

    if not b64:
        return None

    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return None

    max_bytes = int(getattr(settings, "chat_document_max_bytes", 15_728_640))
    if len(raw) > max_bytes or len(raw) < 1:
        return None

    if not is_supported_document(filename, mime):
        ext = resolve_extension(filename, mime)
        if ext not in {".txt", ".md", ".markdown", ".pdf", ".docx", ".doc"}:
            return None

    return raw, filename, mime or ""


def _truncate_text(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    head = text[: max_chars - 120]
    return head + "\n\n[... documento truncado por limite de contexto ...]", True


def prepare_documents_for_chat(
    req: ChatRequest,
    user_text: str,
    *,
    settings: Settings | None = None,
) -> list[PreparedDocument]:
    s = settings or get_settings()
    if not getattr(s, "chat_documents_enabled", True):
        return []

    inputs = collect_documents_from_request(req)
    if not inputs:
        return []

    per_file = int(getattr(s, "chat_document_max_chars_per_file", 24_000))
    total_budget = int(getattr(s, "chat_document_max_chars_total", 48_000))
    remaining = total_budget
    prepared: list[PreparedDocument] = []

    for idx, inp in enumerate(inputs):
        decoded = _decode_document(inp, s)
        if not decoded:
            prepared.append(
                PreparedDocument(
                    index=idx,
                    filename=inp.filename,
                    extension=resolve_extension(inp.filename, inp.mime_type),
                    text="",
                    validation=ChatDocumentValidation(
                        index=idx,
                        filename=inp.filename,
                        extension=resolve_extension(inp.filename, inp.mime_type),
                        pertinent=False,
                        reason="documento_invalido_ou_grande_demais",
                        rejected=True,
                        reject_reason="decode_or_unsupported",
                    ),
                )
            )
            continue

        raw, filename, mime = decoded
        ext = resolve_extension(filename, mime)
        try:
            text, meta = extract_document_bytes(raw, filename, content_type=mime or None)
        except ValueError as exc:
            logger.warning("document_extract_failed", filename=filename, error=str(exc))
            prepared.append(
                PreparedDocument(
                    index=idx,
                    filename=filename,
                    extension=ext,
                    text="",
                    validation=ChatDocumentValidation(
                        index=idx,
                        filename=filename,
                        extension=ext,
                        pertinent=False,
                        reason="extracao_falhou",
                        rejected=True,
                        reject_reason=str(exc)[:300],
                    ),
                )
            )
            continue

        limit = min(per_file, remaining)
        if limit <= 0:
            prepared.append(
                PreparedDocument(
                    index=idx,
                    filename=filename,
                    extension=ext,
                    text="",
                    validation=ChatDocumentValidation(
                        index=idx,
                        filename=filename,
                        extension=ext,
                        pertinent=False,
                        extracted_chars=len(text),
                        reason="limite_contexto_total",
                        rejected=True,
                        reject_reason="total_budget_exceeded",
                    ),
                )
            )
            continue

        clipped, truncated = _truncate_text(text, limit)
        remaining -= len(clipped)
        prepared.append(
            PreparedDocument(
                index=idx,
                filename=filename,
                extension=ext,
                text=clipped,
                validation=ChatDocumentValidation(
                    index=idx,
                    filename=filename,
                    extension=ext,
                    pertinent=True,
                    extracted_chars=int(meta.get("extracted_chars", len(text))),
                    truncated=truncated,
                    reason="ok",
                ),
            )
        )

    return prepared


def build_document_context_block(prepared: list[PreparedDocument]) -> str:
    sections: list[str] = []
    for p in prepared:
        if p.validation.rejected or not p.text.strip():
            continue
        flag = " (trecho)" if p.validation.truncated else ""
        sections.append(
            f"### {p.filename}{flag}\n"
            f"Formato: {p.extension or 'texto'} | caracteres extraídos: {p.validation.extracted_chars}\n\n"
            f"{p.text.strip()}"
        )
    if not sections:
        return ""
    intro = (
        "DOCUMENTOS_ANEXADOS (especificações de projeto — priorize este conteúdo junto com a pergunta; "
        "cite o nome do arquivo quando relevante):\n\n"
    )
    return intro + "\n\n---\n\n".join(sections)


def documents_for_persist(prepared: list[PreparedDocument]) -> list[dict]:
    return [
        {
            "index": p.index,
            "filename": p.filename,
            "extension": p.extension,
            "extracted_chars": p.validation.extracted_chars,
            "truncated": p.validation.truncated,
            "pertinent": p.validation.pertinent,
            "rejected": p.validation.rejected,
            "reject_reason": p.validation.reject_reason,
            "preview": (p.text[:500] + "...") if len(p.text) > 500 else p.text,
        }
        for p in prepared
        if not p.validation.rejected and p.text
    ]


def merge_user_text_with_attachments(
    user_text: str,
    *,
    image_block: str = "",
    document_block: str = "",
) -> str:
    parts = [user_text.strip()] if user_text and user_text.strip() else []
    if document_block:
        parts.append(document_block)
    if image_block:
        parts.append(image_block)
    return "\n\n".join(parts).strip()
