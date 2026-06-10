"""Busca registros nas tabelas Cloud/Marketplace (monolito) e indexa no RAG (Qdrant)."""

from __future__ import annotations

import logging
from typing import Any

from django.db.models import Q

from cloud_marketplace_copilot.models import CopilotContextoTexto, CopilotModule, CopilotRagDocument
from cloud_marketplace_copilot.services.conversys_monolith_context import fetch_conversys_monolith_snapshot
from cloud_marketplace_copilot.services.rag_document_json import ingest_system_json_record

logger = logging.getLogger(__name__)

_MAX_ROWS_PER_DOC = 200


def _normalize_modulo(modulo: str | None) -> str:
    mod = (modulo or CopilotModule.BOTH).strip().lower()
    if mod in {c.value for c in CopilotModule}:
        return mod
    return CopilotModule.BOTH


def _rows_for_ingest(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return [r for r in value if isinstance(r, dict)]
    if isinstance(value, dict):
        return [value]
    return [{"value": value}]


def preview_monolith_tables_for_rag(
    *,
    cliente_id: int,
    modulo: str | None = None,
    include_contexto_texto: bool = True,
) -> dict[str, Any]:
    """Retorna tabelas e contagens disponiveis para indexacao (sem gravar)."""
    mod = _normalize_modulo(modulo)
    snapshot = fetch_conversys_monolith_snapshot(cliente_id, mod)
    tables: list[dict[str, Any]] = []

    if snapshot.get("conversys_apps_configured"):
        for scope, bucket in (
            ("cloud", snapshot.get("cloud_tables") or {}),
            ("marketplace", snapshot.get("marketplace_tables") or {}),
            ("morpheus", snapshot.get("morpheus_tables") or {}),
        ):
            if not isinstance(bucket, dict):
                continue
            for name, raw in bucket.items():
                rows = _rows_for_ingest(raw)
                table_mod = CopilotModule.CLOUD if scope in ("cloud", "morpheus") else CopilotModule.MARKETPLACE
                if mod != CopilotModule.BOTH and mod != table_mod:
                    continue
                tables.append(
                    {
                        "scope": scope,
                        "table": name,
                        "row_count": len(rows),
                        "modulo": table_mod if mod == CopilotModule.BOTH else mod,
                    }
                )

    if include_contexto_texto:
        qs = CopilotContextoTexto.objects.filter(ativo=True).filter(
            Q(cliente_id=cliente_id) | Q(cliente_id__isnull=True)
        )
        if mod != CopilotModule.BOTH:
            qs = qs.filter(Q(modulo=mod) | Q(modulo=CopilotModule.BOTH))
        n = qs.count()
        if n:
            tables.append(
                {
                    "scope": "copilot",
                    "table": "CopilotContextoTexto",
                    "row_count": n,
                    "modulo": mod,
                }
            )

    return {
        "cliente_id": cliente_id,
        "modulo": mod,
        "conversys_configured": bool(snapshot.get("conversys_apps_configured")),
        "note": snapshot.get("note"),
        "errors": snapshot.get("conversys_db_errors") or [],
        "tables": tables,
        "total_documents": len(tables),
        "total_rows": sum(t["row_count"] for t in tables),
    }


def sync_monolith_tables_to_rag(
    *,
    cliente_id: int,
    modulo: str | None = None,
    include_contexto_texto: bool = True,
    force_reindex: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Le tabelas cloud/marketplace do monolito (conversys_apps) e CopilotContextoTexto local;
    grava cada tabela como documento JSON e indexa no Qdrant.
    """
    if cliente_id is None or int(cliente_id) <= 0:
        raise ValueError("cliente_id obrigatorio.")

    mod = _normalize_modulo(modulo)
    preview = preview_monolith_tables_for_rag(
        cliente_id=int(cliente_id),
        modulo=mod,
        include_contexto_texto=include_contexto_texto,
    )

    if dry_run:
        return {"ok": True, "dry_run": True, **preview}

    if not preview["conversys_configured"] and not any(
        t["scope"] == "copilot" for t in preview.get("tables") or []
    ):
        return {
            "ok": False,
            "error": preview.get("note")
            or "Banco conversys_apps nao configurado. Defina CONVERSYS_APPS_DATABASE_URL no .env.",
            **preview,
            "results": [],
        }

    snapshot = fetch_conversys_monolith_snapshot(int(cliente_id), mod)
    results: list[dict[str, Any]] = []

    def _ingest_table(*, scope: str, table_name: str, rows: list[dict[str, Any]], table_modulo: str) -> None:
        if not rows:
            results.append(
                {
                    "scope": scope,
                    "table": table_name,
                    "status": "skipped",
                    "message": "Sem registros",
                    "row_count": 0,
                }
            )
            return
        chunk_rows = rows[:_MAX_ROWS_PER_DOC]
        record_id = f"monolith-{scope}-{table_name}-c{cliente_id}"
        titulo = f"{scope.upper()}: {table_name}"
        payload: dict[str, Any] = {
            "source": "conversys_morpheus" if scope == "morpheus" else "conversys_monolith",
            "scope": scope,
            "table": table_name,
            "cliente_id": int(cliente_id),
            "modulo": table_modulo,
            "row_count": len(rows),
            "rows": chunk_rows,
        }
        if len(rows) > _MAX_ROWS_PER_DOC:
            payload["truncated"] = True
            payload["rows_total"] = len(rows)

        try:
            doc = ingest_system_json_record(
                cliente_id=int(cliente_id),
                modulo=table_modulo,
                payload=payload,
                titulo=titulo[:255],
                record_id=record_id,
                source_metadata={
                    "scope": scope,
                    "table": table_name,
                    "sync": "morpheus_tables" if scope == "morpheus" else "monolith_tables",
                },
                chunk_strategy="context",
                force_reindex=force_reindex,
            )
            results.append(
                {
                    "scope": scope,
                    "table": table_name,
                    "status": doc.status,
                    "document_id": doc.pk,
                    "rag_document_id": doc.rag_document_id,
                    "chunks_count": doc.chunks_count,
                    "row_count": len(chunk_rows),
                    "error_message": doc.error_message or None,
                }
            )
        except Exception as exc:
            logger.exception(
                "monolith_table_rag_sync_failed table=%s cliente_id=%s",
                table_name,
                cliente_id,
            )
            results.append(
                {
                    "scope": scope,
                    "table": table_name,
                    "status": "error",
                    "message": str(exc),
                    "row_count": len(chunk_rows),
                }
            )

    if snapshot.get("conversys_apps_configured"):
        for name, raw in (snapshot.get("cloud_tables") or {}).items():
            if mod in (CopilotModule.CLOUD, CopilotModule.BOTH):
                table_mod = CopilotModule.CLOUD if mod == CopilotModule.BOTH else mod
                _ingest_table(scope="cloud", table_name=name, rows=_rows_for_ingest(raw), table_modulo=table_mod)

        for name, raw in (snapshot.get("morpheus_tables") or {}).items():
            if mod in (CopilotModule.CLOUD, CopilotModule.BOTH):
                table_mod = CopilotModule.CLOUD if mod == CopilotModule.BOTH else mod
                _ingest_table(
                    scope="morpheus",
                    table_name=name,
                    rows=_rows_for_ingest(raw),
                    table_modulo=table_mod,
                )

        for name, raw in (snapshot.get("marketplace_tables") or {}).items():
            if mod in (CopilotModule.MARKETPLACE, CopilotModule.BOTH):
                table_mod = CopilotModule.MARKETPLACE if mod == CopilotModule.BOTH else mod
                _ingest_table(
                    scope="marketplace",
                    table_name=name,
                    rows=_rows_for_ingest(raw),
                    table_modulo=table_mod,
                )

    if include_contexto_texto:
        qs = CopilotContextoTexto.objects.filter(ativo=True).filter(
            Q(cliente_id=int(cliente_id)) | Q(cliente_id__isnull=True)
        )
        if mod != CopilotModule.BOTH:
            qs = qs.filter(Q(modulo=mod) | Q(modulo=CopilotModule.BOTH))
        for row in qs.order_by("ordem", "id"):
            text_mod = row.modulo or mod
            record_id = f"contexto-texto-{row.pk}"
            payload = {
                "source": "copilot_contexto_texto",
                "contexto_texto_id": row.pk,
                "chave": row.chave or "",
                "titulo": row.titulo,
                "conteudo": row.conteudo,
            }
            try:
                doc = ingest_system_json_record(
                    cliente_id=int(cliente_id),
                    modulo=text_mod,
                    payload=payload,
                    titulo=row.titulo[:255],
                    record_id=record_id,
                    source_metadata={"table": "CopilotContextoTexto", "sync": "contexto_texto"},
                    chunk_strategy="context",
                    force_reindex=force_reindex,
                )
                results.append(
                    {
                        "scope": "copilot",
                        "table": "CopilotContextoTexto",
                        "status": doc.status,
                        "document_id": doc.pk,
                        "record_id": record_id,
                        "chunks_count": doc.chunks_count,
                        "row_count": 1,
                        "error_message": doc.error_message or None,
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "scope": "copilot",
                        "table": "CopilotContextoTexto",
                        "status": "error",
                        "record_id": record_id,
                        "message": str(exc),
                    }
                )

    indexed = sum(1 for r in results if r.get("status") == CopilotRagDocument.Status.INDEXED)
    failed = sum(1 for r in results if r.get("status") in ("error", CopilotRagDocument.Status.FAILED))

    return {
        "ok": failed == 0 and indexed > 0,
        "cliente_id": int(cliente_id),
        "modulo": mod,
        "indexed": indexed,
        "failed": failed,
        "total": len(results),
        "preview": preview,
        "results": results,
        "errors": snapshot.get("conversys_db_errors") or [],
    }
