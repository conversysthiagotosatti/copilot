"""Ingestao de registros JSON do sistema em Documentos RAG (arquivo + indice)."""

from __future__ import annotations

import json
import re
from typing import Any

from django.core.files.base import ContentFile

from cloud_marketplace_copilot.models import CopilotModule, CopilotRagDocument
from cloud_marketplace_copilot.services.rag_document import process_rag_document

_MAX_JSON_BYTES = 8 * 1024 * 1024


def _normalize_modulo(modulo: str | None) -> str:
    mod = (modulo or CopilotModule.BOTH).strip().lower()
    if mod in {c.value for c in CopilotModule}:
        return mod
    return CopilotModule.BOTH


def _slug_record_id(record_id: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "-", (record_id or "").strip())[:96]
    return safe.strip("-") or "registro"


def system_record_to_rag_text(
    payload: Any,
    *,
    titulo: str,
    cliente_id: int,
    modulo: str,
    record_id: str = "",
) -> str:
    """Converte JSON do registro em texto estruturado para chunking RAG."""
    lines = [f"# {titulo}", "", f"- Cliente ID: {cliente_id}", f"- Modulo: {modulo}"]
    if record_id:
        lines.append(f"- Registro ID: {record_id}")
    lines.extend(["", "## Dados do registro", ""])
    if isinstance(payload, (dict, list)):
        body = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        body = json.dumps({"value": payload}, ensure_ascii=False, indent=2)
    lines.append(body)
    return "\n".join(lines)


def _json_file_bytes(payload: Any) -> bytes:
    if isinstance(payload, (dict, list)):
        data = payload
    else:
        data = {"value": payload}
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    encoded = raw.encode("utf-8")
    if len(encoded) > _MAX_JSON_BYTES:
        raise ValueError(f"JSON excede {_MAX_JSON_BYTES // (1024 * 1024)} MB apos serializacao.")
    return encoded


def find_json_rag_document(
    *,
    cliente_id: int,
    modulo: str,
    source_record_id: str,
) -> CopilotRagDocument | None:
    rid = (source_record_id or "").strip()
    if not rid:
        return None
    return (
        CopilotRagDocument.objects.filter(
            cliente_id=cliente_id,
            modulo=modulo,
            source_type=CopilotRagDocument.SourceType.SYSTEM_JSON,
            source_record_id=rid,
        )
        .order_by("-updated_at")
        .first()
    )


def ingest_system_json_record(
    *,
    cliente_id: int,
    modulo: str,
    payload: Any,
    titulo: str | None = None,
    record_id: str | None = None,
    source_metadata: dict[str, Any] | None = None,
    collection: str = "",
    chunk_strategy: str = "context",
    force_reindex: bool = True,
    processar: bool = True,
) -> CopilotRagDocument:
    """
    Grava JSON como arquivo .json, cria/atualiza CopilotRagDocument e indexa no RAG.
    Requer cliente_id e modulo na requisicao.
    """
    if cliente_id is None or int(cliente_id) <= 0:
        raise ValueError("cliente_id obrigatorio e deve ser positivo.")

    mod = _normalize_modulo(modulo)
    rid = (record_id or "").strip()
    meta = dict(source_metadata or {})
    meta["ingest"] = "system_json"

    title = (titulo or "").strip()
    if not title:
        title = f"Registro {rid}" if rid else "Registro do sistema"
    title = title[:255]

    json_bytes = _json_file_bytes(payload)
    rag_text = system_record_to_rag_text(
        payload,
        titulo=title,
        cliente_id=int(cliente_id),
        modulo=mod,
        record_id=rid,
    )
    meta["rag_text_chars"] = len(rag_text)

    doc = find_json_rag_document(
        cliente_id=int(cliente_id),
        modulo=mod,
        source_record_id=rid,
    )
    filename = f"{_slug_record_id(rid or str(cliente_id))}.json"

    if doc is None:
        doc = CopilotRagDocument(
            cliente_id=int(cliente_id),
            modulo=mod,
            titulo=title,
            source_type=CopilotRagDocument.SourceType.SYSTEM_JSON,
            source_record_id=rid,
            source_metadata=meta,
            collection=(collection or "").strip(),
            chunk_strategy=(chunk_strategy or "context").strip() or "context",
            status=CopilotRagDocument.Status.PENDING,
            processar_ao_salvar=False,
            ativo=True,
        )
        doc.arquivo.save(filename, ContentFile(json_bytes), save=False)
        doc.save()
        if rid:
            doc.rag_document_id = f"rag-json-{cliente_id}-{mod}-{rid}"[:128]
        else:
            doc.rag_document_id = f"rag-json-{doc.pk}"
        doc.save(update_fields=["rag_document_id"])
    else:
        doc.titulo = title
        doc.modulo = mod
        doc.source_metadata = meta
        if collection:
            doc.collection = collection.strip()
        if chunk_strategy:
            doc.chunk_strategy = chunk_strategy.strip()
        doc.status = CopilotRagDocument.Status.PENDING
        doc.error_message = ""
        doc.arquivo.save(filename, ContentFile(json_bytes), save=False)
        doc.save(
            update_fields=[
                "titulo",
                "modulo",
                "source_metadata",
                "collection",
                "chunk_strategy",
                "status",
                "error_message",
                "arquivo",
                "updated_at",
            ]
        )

    if processar:
        process_rag_document(doc, force=force_reindex)

    return doc
