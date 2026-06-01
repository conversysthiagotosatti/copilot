"""Reprocessamento completo da base RAG de um cliente (purge + reindex premium)."""

from __future__ import annotations

import logging
from typing import Any

from cloud_marketplace_copilot.models import CopilotModule, CopilotRagDocument
from cloud_marketplace_copilot.services.rag_document import process_rag_document, purge_rag_document
from cloud_marketplace_copilot.services.rag_marketplace_tables_sync import sync_monolith_tables_to_rag

logger = logging.getLogger(__name__)


def _normalize_modulo(modulo: str | None) -> str | None:
    if not modulo:
        return None
    mod = modulo.strip().lower()
    if mod in {c.value for c in CopilotModule}:
        return mod
    return None


def reprocess_rag_base(
    *,
    cliente_id: int,
    modulo: str | None = None,
    source_type: str | None = None,
    only_failed: bool = False,
    purge_before_reindex: bool = True,
    include_monolith_tables: bool = False,
    include_contexto_texto: bool = True,
) -> dict[str, Any]:
    """
    Reindexa todos os CopilotRagDocument ativos do cliente no Qdrant (pipeline premium no copilot).
    Opcionalmente re-sincroniza tabelas do monólito.
    """
    mod = _normalize_modulo(modulo)
    st = (source_type or "").strip().lower() or None

    qs = CopilotRagDocument.objects.filter(cliente_id=cliente_id, ativo=True).order_by("id")
    if mod:
        qs = qs.filter(modulo=mod)
    if st in {CopilotRagDocument.SourceType.FILE, CopilotRagDocument.SourceType.SYSTEM_JSON}:
        qs = qs.filter(source_type=st)
    if only_failed:
        qs = qs.filter(status=CopilotRagDocument.Status.FAILED)

    results: list[dict[str, Any]] = []
    indexed = 0
    failed = 0
    skipped = 0

    for doc in qs:
        if not doc.arquivo:
            skipped += 1
            results.append(
                {
                    "document_id": doc.pk,
                    "titulo": doc.titulo,
                    "status": "skipped",
                    "message": "Sem arquivo anexado.",
                }
            )
            continue

        doc_id = doc.ensure_rag_document_id()
        if purge_before_reindex and doc.status in (
            CopilotRagDocument.Status.INDEXED,
            CopilotRagDocument.Status.FAILED,
            CopilotRagDocument.Status.PROCESSING,
        ):
            purge_rag_document(doc)

        process_rag_document(doc, force=True)
        ok = doc.status == CopilotRagDocument.Status.INDEXED
        if ok:
            indexed += 1
        else:
            failed += 1
        results.append(
            {
                "document_id": doc.pk,
                "rag_document_id": doc_id,
                "titulo": doc.titulo,
                "status": doc.status,
                "chunks_count": doc.chunks_count,
                "message": (doc.error_message or "")[:300],
            }
        )
        logger.info(
            "rag_reprocess_document",
            extra={"doc_pk": doc.pk, "status": doc.status, "chunks": doc.chunks_count},
        )

    monolith: dict[str, Any] | None = None
    monolith_indexed = 0
    monolith_failed = 0
    if include_monolith_tables:
        try:
            monolith = sync_monolith_tables_to_rag(
                cliente_id=cliente_id,
                modulo=mod,
                include_contexto_texto=include_contexto_texto,
                force_reindex=True,
                dry_run=False,
            )
            if monolith:
                monolith_indexed = int(monolith.get("indexed") or 0)
                monolith_failed = int(monolith.get("failed") or 0)
        except Exception as exc:
            logger.exception("rag_reprocess_monolith_failed")
            monolith = {"ok": False, "error": str(exc)}

    total_docs = len(results)
    ok = failed == 0 and monolith_failed == 0 and (monolith is None or monolith.get("ok", True))

    msg = (
        f"Documentos RAG: {indexed} indexado(s), {failed} falha(s), "
        f"{skipped} ignorado(s) de {total_docs}."
    )
    if include_monolith_tables:
        msg += f" Monólito: {monolith_indexed} tabela(s) indexada(s), {monolith_failed} falha(s)."

    return {
        "ok": ok,
        "cliente_id": cliente_id,
        "modulo": mod,
        "source_type": st,
        "only_failed": only_failed,
        "documents_total": total_docs,
        "documents_indexed": indexed,
        "documents_failed": failed,
        "documents_skipped": skipped,
        "monolith_indexed": monolith_indexed,
        "monolith_failed": monolith_failed,
        "include_monolith_tables": include_monolith_tables,
        "monolith_sync": monolith,
        "results": results,
        "message": msg,
    }
