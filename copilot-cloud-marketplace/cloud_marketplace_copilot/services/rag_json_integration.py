"""Dados para a pagina de acompanhamento da integracao JSON → RAG."""

from __future__ import annotations

from typing import Any

from django.conf import settings

from cloud_marketplace_copilot.models import CopilotModule, CopilotRagDocument


def _default_cliente_id() -> int:
    raw = getattr(settings, "COPILOT_DEFAULT_CLIENTE_ID", 1)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


def list_json_rag_integrations(
    *,
    cliente_id: int | None = None,
    modulo: str | None = None,
    source_type: str | None = None,
    limit: int = 80,
) -> dict[str, Any]:
    """
    Lista documentos RAG do cliente para a pagina de acompanhamento.
    Por padrao inclui arquivo (upload) e JSON do sistema; use source_type para filtrar.
    """
    qs = CopilotRagDocument.objects.all().order_by("-updated_at", "-id")
    if cliente_id is not None:
        qs = qs.filter(cliente_id=cliente_id)
    if modulo:
        mod = modulo.strip().lower()
        if mod in {c.value for c in CopilotModule}:
            qs = qs.filter(modulo=mod)
    st = (source_type or "").strip().lower()
    if st in {CopilotRagDocument.SourceType.FILE, CopilotRagDocument.SourceType.SYSTEM_JSON}:
        qs = qs.filter(source_type=st)

    rows: list[dict[str, Any]] = []
    summary = {
        "total": 0,
        "indexed": 0,
        "failed": 0,
        "pending": 0,
        "processing": 0,
        "purged": 0,
    }
    for doc in qs[: max(limit, 1)]:
        summary["total"] += 1
        st = doc.status
        if st in summary:
            summary[st] += 1
        rows.append(
            {
                "id": doc.pk,
                "titulo": doc.titulo,
                "cliente_id": doc.cliente_id,
                "modulo": doc.modulo,
                "modulo_label": doc.get_modulo_display(),
                "source_type": doc.source_type,
                "source_type_label": doc.get_source_type_display(),
                "source_record_id": doc.source_record_id or "",
                "rag_document_id": doc.rag_document_id or doc.ensure_rag_document_id(),
                "status": st,
                "status_label": doc.get_status_display(),
                "chunks_count": doc.chunks_count,
                "extracted_chars": doc.extracted_chars,
                "error_message": (doc.error_message or "")[:400],
                "ativo": doc.ativo,
                "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
                "admin_url": f"/admin/cloud_marketplace_copilot/copilotragdocument/{doc.pk}/change/",
            }
        )
    return {"rows": rows, "summary": summary}


def integration_page_context(
    *,
    cliente_id: int | None = None,
    modulo: str | None = None,
    source_type: str | None = None,
) -> dict[str, Any]:
    cid = cliente_id if cliente_id is not None else _default_cliente_id()
    mod = (modulo or "").strip().lower() or None
    src = (source_type or "").strip().lower() or None
    data = list_json_rag_integrations(cliente_id=cid, modulo=mod, source_type=src)
    return {
        "selected_cliente_id": cid,
        "selected_modulo": mod or "",
        "selected_source_type": src or "",
        "modulos": CopilotModule.choices,
        "source_types": CopilotRagDocument.SourceType.choices,
        "integrations": data,
    }
