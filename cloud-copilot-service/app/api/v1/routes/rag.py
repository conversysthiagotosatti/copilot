from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app.api.deps import require_matching_tenant
from app.config.logging import get_logger
from app.config.settings import get_settings
from app.rag.chunking import chunk_by_context, chunk_text
from app.rag.document_extraction import (
    extract_document_bytes,
    is_supported_document,
    recommended_chunk_strategy,
    resolve_extension,
)
from app.rag.governance.ingest_guard import IngestGovernanceError
from app.rag.retriever import RagRetriever
from app.rag.json_ingest import build_system_json_rag_text
from app.schemas.rag import (
    RAGChunk,
    RAGExploreRequest,
    RAGExploreResponse,
    RAGIngestJsonRequest,
    RAGIngestRequest,
    RAGPurgeRequest,
    RAGQueryRequest,
    RAGQueryResponse,
)
from app.security.hallucination import HallucinationGuard
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/rag", tags=["rag"])
logger = get_logger(__name__)

_retriever = RagRetriever()
_guard = HallucinationGuard()


def _docs_to_rag_chunks(rows: list) -> list[RAGChunk]:
    from app.schemas.rag import RAGChunk as RC
    import uuid as _uuid

    out: list[RAGChunk] = []
    for doc, score in rows:
        meta = dict(doc.metadata or {})
        chunk_id = str(meta.get("document_id", _uuid.uuid4()))
        out.append(
            RC(
                id=chunk_id,
                score=float(score),
                text=doc.page_content or "",
                metadata=meta,
            )
        )
    return out


@router.post("/explore", response_model=RAGExploreResponse)
async def rag_explore(
    body: RAGExploreRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.rag_read)),
) -> RAGExploreResponse:
    """Inspeciona chunks no Qdrant (por document_id ou busca semantica)."""
    require_matching_tenant(request, body.tenant_id)
    settings = get_settings()
    from app.rag.collection_resolver import resolve_search_collections
    from app.rag.qdrant_search import scroll_chunks_by_document, semantic_search_filtered

    collections = resolve_search_collections(body.tenant_id, body.collection, settings)
    if not collections:
        return RAGExploreResponse(
            tenant_id=body.tenant_id,
            collection=body.collection,
            document_id=body.document_id,
            chunks=[],
            mode="empty",
            vector_backend=_retriever.vector_backend(body.openai_api_key),
        )

    meta = dict(body.metadata or {})
    meta.setdefault("tenant_id", str(body.tenant_id))
    all_rows: list = []
    mode = "semantic"

    if body.document_id:
        mode = "scroll"
        for coll in collections:
            all_rows.extend(
                scroll_chunks_by_document(
                    collection_name=coll,
                    tenant_id=body.tenant_id,
                    document_id=body.document_id,
                    settings=settings,
                    limit=body.top_k,
                )
            )
    else:
        q = (body.query or "").strip() or "documentacao operacional cloud"
        for coll in collections:
            all_rows.extend(
                semantic_search_filtered(
                    collection_name=coll,
                    tenant_id=body.tenant_id,
                    query=q,
                    limit=body.top_k,
                    settings=settings,
                    metadata_filters=meta,
                    openai_api_key=body.openai_api_key,
                    score_threshold=0.0,
                )
            )

    chunks = _docs_to_rag_chunks(all_rows[: body.top_k])
    return RAGExploreResponse(
        tenant_id=body.tenant_id,
        collection=body.collection or (collections[0] if collections else None),
        document_id=body.document_id,
        chunks=chunks,
        mode=mode,
        vector_backend=_retriever.vector_backend(body.openai_api_key),
    )


@router.post("/query", response_model=RAGQueryResponse)
async def rag_query(
    body: RAGQueryRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.rag_read)),
) -> RAGQueryResponse:
    require_matching_tenant(request, body.tenant_id)
    outcome = await _retriever.retrieve(
        body.tenant_id,
        body.query,
        top_k=body.top_k,
        collection=body.collection,
        context_hints=body.context_hints,
        multi_query=body.multi_query,
        openai_api_key=body.openai_api_key,
        metadata_filters=body.metadata,
    )
    chunks = outcome.chunks
    suff = _guard.evaluate(chunks)
    return RAGQueryResponse(
        tenant_id=body.tenant_id,
        chunks=chunks,
        sufficient=suff.sufficient,
        vector_backend=_retriever.vector_backend(body.openai_api_key),
    )


@router.post("/purge", response_model=dict)
async def rag_purge(
    body: RAGPurgeRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.rag_write)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    try:
        return await _retriever.purge(
            body.tenant_id,
            body.document_id,
            collection=body.collection,
            metadata=body.metadata,
        )
    except Exception as exc:
        logger.exception("rag_purge_failed", document_id=body.document_id)
        raise HTTPException(status_code=503, detail=f"Falha ao remover do RAG: {exc}") from exc


@router.post("/ingest", response_model=dict)
async def rag_ingest(
    body: RAGIngestRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.rag_write)),
) -> dict:
    require_matching_tenant(request, body.tenant_id)
    try:
        result = await _retriever.ingest(
            body.tenant_id,
            body.document_id,
            body.text,
            metadata=body.metadata,
            collection=body.collection,
            chunk_strategy=body.chunk_strategy,
            max_chunk_chars=body.max_chunk_chars,
            chunk_overlap=body.chunk_overlap,
            openai_api_key=body.openai_api_key,
        )
        return result
    except IngestGovernanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        logger.warning("rag_ingest_config", error=str(exc))
        if body.chunk_strategy == "fixed":
            pieces = list(
                chunk_text(
                    body.text,
                    max_chars=body.max_chunk_chars,
                    overlap=body.chunk_overlap,
                    strategy="fixed",
                )
            )
            preview = [{"text_preview": p[:240], "context_path": None} for p in pieces[:24]]
        else:
            ctx_chunks = list(
                chunk_by_context(
                    body.text,
                    max_chars=body.max_chunk_chars,
                    overlap=body.chunk_overlap,
                )
            )
            pieces = [c.text for c in ctx_chunks]
            preview = [
                {
                    "context_path": c.context_path or None,
                    "section_title": c.section_title,
                    "chars": len(c.text),
                    "text_preview": c.text[:240],
                }
                for c in ctx_chunks[:24]
            ]
        return {
            "tenant_id": str(body.tenant_id),
            "document_id": body.document_id,
            "chunk_strategy": body.chunk_strategy,
            "chunks": len(pieces),
            "chunk_preview": preview,
            "vector_backend": "none",
            "warning": str(exc),
            "note": "Configure OPENAI_API_KEY, QDRANT_URL e RAG_EMBEDDING_MODEL=text-embedding-3-large.",
        }
    except Exception as exc:
        logger.exception("rag_ingest_failed", document_id=body.document_id)
        detail = str(exc).strip() or exc.__class__.__name__
        if "connect" in detail.lower() or "connection" in detail.lower() or "refused" in detail.lower():
            detail = (
                f"{detail}. Verifique se o Qdrant esta rodando em "
                f"{get_settings().qdrant_url} (ex.: docker compose up qdrant)."
            )
        raise HTTPException(status_code=503, detail=f"Falha ao ingerir no RAG: {detail}") from exc


@router.post("/ingest/json", response_model=dict)
async def rag_ingest_json(
    body: RAGIngestJsonRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.rag_write)),
) -> dict:
    """Recebe JSON de registro do sistema (cliente_id + module obrigatorios) e indexa no RAG."""
    require_matching_tenant(request, body.tenant_id)
    title = (body.titulo or "").strip() or (
        f"Registro {body.record_id}" if body.record_id else "Registro do sistema"
    )
    full_text = build_system_json_rag_text(
        body.payload,
        titulo=title[:255],
        cliente_id=body.cliente_id,
        module=body.module.strip().lower(),
        record_id=(body.record_id or "").strip(),
    )
    metadata = {
        **body.metadata,
        "source": "system_json",
        "cliente_id": body.cliente_id,
        "module": body.module.strip().lower(),
        "document_type": "system_json",
        "title": title[:255],
    }
    if body.record_id:
        metadata["source_record_id"] = body.record_id.strip()
    ingest_body = RAGIngestRequest(
        tenant_id=body.tenant_id,
        document_id=body.document_id,
        text=full_text,
        metadata=metadata,
        collection=body.collection or "enterprise_docs",
        openai_api_key=body.openai_api_key,
        chunk_strategy=body.chunk_strategy,
        max_chunk_chars=body.max_chunk_chars,
        chunk_overlap=body.chunk_overlap,
    )
    try:
        result = await _retriever.ingest(
            ingest_body.tenant_id,
            ingest_body.document_id,
            ingest_body.text,
            metadata=ingest_body.metadata,
            collection=ingest_body.collection or "enterprise_docs",
            chunk_strategy=ingest_body.chunk_strategy,
            max_chunk_chars=ingest_body.max_chunk_chars,
            chunk_overlap=ingest_body.chunk_overlap,
            openai_api_key=ingest_body.openai_api_key,
        )
        result["source"] = "system_json"
        result["cliente_id"] = body.cliente_id
        result["module"] = body.module
        result["record_id"] = body.record_id
        return result
    except IngestGovernanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("rag_ingest_json_failed", document_id=body.document_id)
        raise HTTPException(status_code=503, detail=f"Falha ao ingerir JSON: {exc}") from exc


@router.post("/ingest/file", response_model=dict)
async def rag_ingest_file(
    request: Request,
    tenant_id: UUID = Form(...),
    document_id: str = Form(..., min_length=1),
    file: UploadFile = File(...),
    title: str | None = Form(None),
    collection: str | None = Form(None),
    chunk_strategy: str | None = Form(None),
    max_chunk_chars: int | None = Form(None),
    chunk_overlap: int | None = Form(None),
    openai_api_key: str | None = Form(None),
    module: str | None = Form(None),
    document_type: str | None = Form(None),
    cliente_id: int | None = Form(None),
    _auth: TenantContext = Depends(require_permissions(Permission.rag_write)),
) -> dict:
    """Ingest office/PDF documents: extract text, chunk semantically, index in Qdrant."""
    require_matching_tenant(request, tenant_id)
    settings = get_settings()
    max_bytes = settings.rag_ingest_max_file_mb * 1024 * 1024
    raw = await file.read()
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Arquivo excede {settings.rag_ingest_max_file_mb} MB",
        )
    filename = file.filename or "document.bin"
    if not is_supported_document(filename, file.content_type):
        ext = resolve_extension(filename, file.content_type)
        raise HTTPException(
            status_code=400,
            detail=f"Formato nao suportado ({ext or 'desconhecido'})",
        )
    try:
        text, extract_meta = extract_document_bytes(
            raw, filename, content_type=file.content_type
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    strategy = (chunk_strategy or recommended_chunk_strategy(filename, file.content_type)).strip()
    if strategy not in ("semantic", "context", "fixed"):
        strategy = "semantic"

    display_title = (title or Path(filename).stem).strip()
    header = f"# {display_title}\n\n" if display_title else ""
    full_text = f"{header}{text}"

    metadata = {
        **extract_meta,
        "source": "rag_file_upload",
        "title": display_title or filename,
    }
    if module:
        metadata["module"] = module
    if document_type:
        metadata["document_type"] = document_type
    if cliente_id is not None and cliente_id > 0:
        metadata["cliente_id"] = cliente_id

    body = RAGIngestRequest(
        tenant_id=tenant_id,
        document_id=document_id,
        text=full_text,
        metadata=metadata,
        collection=collection,
        openai_api_key=openai_api_key,
        chunk_strategy=strategy,  # type: ignore[arg-type]
        max_chunk_chars=max_chunk_chars or settings.rag_default_chunk_chars,
        chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.rag_default_chunk_overlap,
    )
    try:
        result = await _retriever.ingest(
            body.tenant_id,
            body.document_id,
            body.text,
            metadata=body.metadata,
            collection=body.collection,
            chunk_strategy=body.chunk_strategy,
            max_chunk_chars=body.max_chunk_chars,
            chunk_overlap=body.chunk_overlap,
            openai_api_key=body.openai_api_key,
        )
        result["extracted_chars"] = extract_meta.get("extracted_chars", len(text))
        result["source_filename"] = filename
        result["chunk_strategy_applied"] = strategy
        return result
    except IngestGovernanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("rag_ingest_file_failed", document_id=document_id)
        raise HTTPException(status_code=503, detail=f"Falha ao ingerir arquivo: {exc}") from exc
