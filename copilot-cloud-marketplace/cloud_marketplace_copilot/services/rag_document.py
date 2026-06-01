"""Process CopilotRagDocument uploads via cloud-copilot /rag/ingest/file."""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import UUID

import httpx
from django.conf import settings

from cloud_marketplace_copilot.models import CopilotRagDocument
from cloud_marketplace_copilot.services.cloud_copilot_client import _service_jwt
from cloud_marketplace_copilot.services.openai_key import (
    first_cliente_id_with_openai_key,
    resolve_openai_api_key,
)

logger = logging.getLogger(__name__)


def _tenant_id() -> str | None:
    raw = (getattr(settings, "CLOUD_COPILOT_TENANT_ID", "") or "").strip()
    try:
        return str(UUID(raw))
    except ValueError:
        return None


def process_rag_document(doc: CopilotRagDocument, *, force: bool = False) -> CopilotRagDocument:
    """
    Extract + ingest file into Qdrant through cloud-copilot-service.
    Updates doc.status, chunks_count, error_message.
    """
    if not doc.arquivo:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = "Nenhum arquivo anexado."
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    if doc.status == CopilotRagDocument.Status.INDEXED and not force:
        return doc

    base = (getattr(settings, "CLOUD_COPILOT_API_BASE_URL", "") or "").strip().rstrip("/")
    if not base:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = "CLOUD_COPILOT_API_BASE_URL nao configurado."
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    token = _service_jwt()
    if not token:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = "JWT do cloud-copilot indisponivel."
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    tenant_id = _tenant_id()
    if not tenant_id:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = "CLOUD_COPILOT_TENANT_ID invalido."
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    cid = doc.cliente_id
    if cid is None:
        raw_default = (getattr(settings, "CLOUD_COPILOT_DEFAULT_CLIENTE_ID", "") or "").strip()
        if raw_default.isdigit():
            cid = int(raw_default)
    if cid is None:
        cid = first_cliente_id_with_openai_key()

    api_key = resolve_openai_api_key(cid) if cid else ""
    if not api_key:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = "OpenAI API key nao encontrada (ParametroCliente)."
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    if not doc.pk:
        doc.save()

    doc_id = doc.ensure_rag_document_id()
    if doc.rag_document_id != doc_id:
        doc.rag_document_id = doc_id
        doc.save(update_fields=["rag_document_id"])

    doc.status = CopilotRagDocument.Status.PROCESSING
    doc.error_message = ""
    doc.save(update_fields=["status", "error_message", "updated_at"])

    path = Path(doc.arquivo.path)
    filename = path.name
    url = f"{base}/api/v1/rag/ingest/file"

    strategy = (doc.chunk_strategy or "auto").strip()
    if strategy == "auto":
        strategy = ""

    document_type = "system_json" if doc.source_type == CopilotRagDocument.SourceType.SYSTEM_JSON else "knowledge_base"
    data = {
        "tenant_id": tenant_id,
        "document_id": doc_id,
        "title": doc.titulo,
        "collection": doc.resolved_collection(),
        "module": doc.modulo,
        "document_type": document_type,
        "openai_api_key": api_key,
    }
    if doc.cliente_id is not None:
        data["cliente_id"] = str(doc.cliente_id)
    if strategy:
        data["chunk_strategy"] = strategy

    try:
        with path.open("rb") as fh:
            files = {"file": (filename, fh)}
            with httpx.Client(timeout=600.0) as client:
                r = client.post(
                    url,
                    data=data,
                    files=files,
                    headers={"Authorization": f"Bearer {token}"},
                )
    except httpx.HTTPError as exc:
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = f"Erro de conexao com cloud-copilot: {exc}"
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    if r.status_code >= 400:
        detail = r.text[:500]
        try:
            detail = r.json().get("detail", detail)
        except Exception:
            pass
        doc.status = CopilotRagDocument.Status.FAILED
        doc.error_message = f"HTTP {r.status_code}: {detail}"
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return doc

    payload = r.json()
    doc.status = CopilotRagDocument.Status.INDEXED
    doc.chunks_count = int(payload.get("chunks") or 0)
    doc.extracted_chars = int(payload.get("extracted_chars") or 0)
    doc.vector_backend = str(payload.get("vector_backend") or "")
    doc.error_message = ""
    preview = payload.get("chunk_preview")
    if isinstance(preview, list):
        doc.rag_chunks_preview = preview[:48]
    doc.save(
        update_fields=[
            "status",
            "chunks_count",
            "extracted_chars",
            "vector_backend",
            "error_message",
            "rag_chunks_preview",
            "updated_at",
        ]
    )
    logger.info(
        "rag_document_indexed",
        extra={"doc_pk": doc.pk, "chunks": doc.chunks_count, "chars": doc.extracted_chars},
    )
    return doc


def purge_rag_document(doc: CopilotRagDocument) -> bool:
    """Remove vectors from RAG for this document."""
    base = (getattr(settings, "CLOUD_COPILOT_API_BASE_URL", "") or "").strip().rstrip("/")
    token = _service_jwt()
    tenant_id = _tenant_id()
    doc_id = doc.ensure_rag_document_id()
    if not base or not token or not tenant_id or not doc_id:
        return False

    url = f"{base}/api/v1/rag/purge"
    body = {
        "tenant_id": tenant_id,
        "document_id": doc_id,
        "collection": doc.resolved_collection(),
        "metadata": {"module": doc.modulo, "source": "copilot_rag_document"},
    }
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        if r.status_code < 400:
            doc.status = CopilotRagDocument.Status.PURGED
            doc.chunks_count = 0
            doc.save(update_fields=["status", "chunks_count", "updated_at"])
            return True
    except httpx.HTTPError as exc:
        logger.warning("rag_document_purge_failed", extra={"doc_pk": doc.pk, "error": str(exc)})
    return False
