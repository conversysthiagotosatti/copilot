"""RAG com LangChain: embeddings OpenAI (text-embedding-3-large) + Qdrant."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any
from uuid import UUID

from langchain_core.documents import Document
from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.chunking import ContextChunk, chunk_by_context, chunk_text
from app.rag.collection_resolver import qdrant_collection_name, resolve_search_collections
from app.rag.collections import list_tenant_collections, rag_collection_name
from app.rag.qdrant_optimize import ensure_collection_optimized
from app.rag.semantic_chunking import semantic_chunk_document
from app.rag.embeddings import embedding_vector_size, get_openai_embeddings
from qdrant_client.http import models as qdrant_models

from app.rag.performance import (
    deduplicate_chunks,
    get_cached_vectorstore,
    merge_and_rerank,
    parallel_similarity_search,
    retrieval_cache_key,
)
from app.rag.qdrant_client import build_qdrant_client
from app.schemas.rag import RAGChunk

logger = get_logger(__name__)


def _qdrant_collection_name(tenant_id: UUID, collection: str | None, settings: Settings) -> str:
    return qdrant_collection_name(tenant_id, collection, settings)


def _ensure_qdrant_collection(coll_name: str, settings: Settings) -> None:
    ensure_collection_optimized(coll_name, settings)


def _collection_exists(coll_name: str, settings: Settings) -> bool:
    from app.rag.qdrant_search import collection_exists

    return collection_exists(coll_name, settings)


def _get_vectorstore(
    collection_name: str,
    settings: Settings,
    *,
    openai_api_key: str | None = None,
):
    from langchain_qdrant import QdrantVectorStore

    embeddings = get_openai_embeddings(settings, api_key=openai_api_key)
    return QdrantVectorStore(
        client=build_qdrant_client(settings),
        collection_name=collection_name,
        embedding=embeddings,
    )


def _docs_from_ingest(
    tenant_id: UUID,
    document_id: str,
    pieces: list[str],
    ctx_chunks: list[ContextChunk] | None,
    base_metadata: dict[str, Any],
    collection: str | None,
) -> list[Document]:
    docs: list[Document] = []
    for i, text in enumerate(pieces):
        meta = {
            **base_metadata,
            "tenant_id": str(tenant_id),
            "document_id": document_id,
            "chunk_index": i,
            "text": text,
        }
        for key in ("module", "provider", "environment", "document_type", "tags"):
            if key in base_metadata and base_metadata[key] is not None:
                meta[key] = base_metadata[key]
        if collection:
            meta["collection"] = collection
        if ctx_chunks and i < len(ctx_chunks):
            cc = ctx_chunks[i]
            if cc.context_path:
                meta["context_path"] = cc.context_path
            if cc.section_title:
                meta["section_title"] = cc.section_title
        docs.append(Document(page_content=text, metadata=meta))
    return docs


def _ingest_sync(
    tenant_id: UUID,
    document_id: str,
    text: str,
    *,
    metadata: dict[str, Any],
    collection: str | None,
    chunk_strategy: str,
    max_chunk_chars: int,
    chunk_overlap: int,
    settings: Settings,
    openai_api_key: str | None = None,
) -> dict[str, Any]:
    if getattr(settings, "rag_governance_enabled", True):
        from app.rag.governance.ingest_guard import prepare_ingest_metadata

        metadata, collection = prepare_ingest_metadata(tenant_id, metadata, collection)
    if getattr(settings, "runtime_optimized_chunking_on_ingest", False):
        max_chunk_chars = int(
            getattr(settings, "runtime_optimized_chunk_chars", max_chunk_chars)
        )
        chunk_overlap = int(
            getattr(settings, "runtime_optimized_chunk_overlap", chunk_overlap)
        )
    coll_name = _qdrant_collection_name(tenant_id, collection, settings)

    use_premium = getattr(settings, "rag_premium_ingest_enabled", True) and chunk_strategy in (
        "semantic",
        "context",
        "premium",
        "",
    )
    if use_premium and (text or "").strip():
        from app.rag.ingestion.indexer import index_premium_chunks
        from app.rag.ingestion.pipeline import PremiumIngestionPipeline

        doc_name = str(
            metadata.get("document_name")
            or metadata.get("title")
            or metadata.get("filename")
            or document_id
        )
        result = PremiumIngestionPipeline(settings).run(
            text,
            document_id=document_id,
            document_name=doc_name,
            source_type=str(metadata.get("document_type") or metadata.get("source_type") or "text"),
            language=str(metadata.get("language") or "pt"),
            base_metadata=metadata,
            openai_api_key=openai_api_key,
        )
        indexed = index_premium_chunks(
            result,
            tenant_id=tenant_id,
            collection_name=coll_name,
            settings=settings,
            base_metadata=metadata,
            collection=collection,
            openai_api_key=openai_api_key,
            index_parents=settings.rag_premium_index_parents,
        )
        return {
            "tenant_id": str(tenant_id),
            "document_id": document_id,
            "chunk_strategy": "premium_semantic",
            "chunks": indexed.get("chunks", 0),
            "children": indexed.get("children", 0),
            "parents": indexed.get("parents", 0),
            "chunk_preview": indexed.get("chunk_preview", []),
            "ingestion_metrics": result.metrics,
            "vector_backend": "openai_qdrant",
            "qdrant_collection": coll_name,
            "embedding_model": settings.rag_embedding_model,
            "embedding_dimensions": embedding_vector_size(settings),
        }

    max_chars = max_chunk_chars or settings.rag_default_chunk_chars
    overlap = chunk_overlap if chunk_overlap is not None else settings.rag_default_chunk_overlap
    ctx_chunks: list[ContextChunk] | None = None
    if chunk_strategy == "fixed":
        pieces = list(
            chunk_text(
                text,
                max_chars=max_chars,
                overlap=overlap,
                strategy="fixed",
            )
        )
        preview = [{"text_preview": p[:240], "context_path": None} for p in pieces[:24]]
    elif chunk_strategy == "semantic" or (
        chunk_strategy == "context" and settings.rag_semantic_chunking
    ):
        ctx_chunks = list(semantic_chunk_document(text, max_chars=max_chars, overlap=overlap))
        pieces = [c.text for c in ctx_chunks]
        chunk_strategy = "semantic"
        preview = [
            {
                "context_path": c.context_path or None,
                "section_title": c.section_title,
                "chars": len(c.text),
                "text_preview": c.text[:240],
            }
            for c in ctx_chunks[:24]
        ]
    else:
        ctx_chunks = list(chunk_by_context(text, max_chars=max_chars, overlap=overlap))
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

    if not pieces:
        return {
            "tenant_id": str(tenant_id),
            "document_id": document_id,
            "chunks": 0,
            "chunk_preview": [],
            "vector_backend": "openai_qdrant",
            "qdrant_collection": coll_name,
        }

    docs = _docs_from_ingest(
        tenant_id, document_id, pieces, ctx_chunks, metadata, collection
    )
    _ensure_qdrant_collection(coll_name, settings)
    store = _get_vectorstore(coll_name, settings, openai_api_key=openai_api_key)
    ids = [
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"{tenant_id}:{document_id}:{i}"))
        for i in range(len(docs))
    ]
    store.add_documents(documents=docs, ids=ids)

    return {
        "tenant_id": str(tenant_id),
        "document_id": document_id,
        "chunk_strategy": chunk_strategy,
        "chunks": len(pieces),
        "chunk_preview": preview,
        "vector_backend": "openai_qdrant",
        "qdrant_collection": coll_name,
        "embedding_model": settings.rag_embedding_model,
        "embedding_dimensions": embedding_vector_size(settings),
    }


def _docs_to_chunks(results: list[tuple[Document, float]]) -> list[RAGChunk]:
    out: list[RAGChunk] = []
    for doc, score in results:
        meta = dict(doc.metadata or {})
        text = doc.page_content or str(meta.get("text", ""))
        chunk_id = str(meta.get("chunk_id") or meta.get("document_id", uuid.uuid4()))
        out.append(
            RAGChunk(
                id=chunk_id,
                score=float(score),
                text=text,
                metadata={k: v for k, v in meta.items() if k != "text"},
            )
        )
    return out


def _similarity_search_safe(
    tenant_id: UUID,
    coll_name: str,
    query: str,
    *,
    k: int,
    settings: Settings,
    openai_api_key: str | None,
) -> list[tuple[Document, float]]:
    if not _collection_exists(coll_name, settings):
        return []
    cache_vs_key = f"{coll_name}:{(openai_api_key or '')[:12]}"
    store = get_cached_vectorstore(
        cache_vs_key,
        lambda: _get_vectorstore(coll_name, settings, openai_api_key=openai_api_key),
    )
    try:
        return store.similarity_search_with_score(query, k=k)
    except Exception as exc:
        logger.warning("rag_search_failed", collection=coll_name, error=str(exc))
        return []


def _merge_scored_docs(batches: list[list[tuple[Document, float]]], top_k: int) -> list[tuple[Document, float]]:
    best: dict[str, tuple[Document, float]] = {}
    for batch in batches:
        for doc, score in batch:
            key = doc.page_content
            if key not in best or score > best[key][1]:
                best[key] = (doc, score)
    return sorted(best.values(), key=lambda x: x[1], reverse=True)[:top_k]


def _retrieve_sync(
    tenant_id: UUID,
    query: str,
    *,
    top_k: int,
    collection: str | None,
    context_hints: str | None,
    multi_query: bool,
    settings: Settings,
    openai_api_key: str | None = None,
    metadata_filters: dict[str, Any] | None = None,
) -> list[RAGChunk]:
    if settings.rag_pipeline_enabled:
        from app.rag.pipeline.orchestrator import retrieve_via_pipeline

        return retrieve_via_pipeline(
            tenant_id,
            query,
            collection=collection,
            metadata_filters=metadata_filters,
            context_hints=context_hints,
            multi_query=multi_query,
            openai_api_key=openai_api_key,
            settings=settings,
        )

    q = (query or "").strip()
    hints = (context_hints or "").strip()[:6000]
    search_k = max(top_k, settings.rag_retrieve_top_k)
    llm_k = min(settings.rag_llm_top_k, search_k)
    collections = resolve_search_collections(tenant_id, collection, settings)
    if not collections:
        logger.info("rag_no_collections_for_tenant", tenant_id=str(tenant_id))
        return []

    resolved_key = (openai_api_key or "").strip()
    if not resolved_key and settings.openai_api_key:
        resolved_key = settings.openai_api_key.get_secret_value().strip()

    use_lc_multi = bool(
        len(collections) == 1
        and settings.rag_langchain_multi_query
        and multi_query
        and resolved_key
        and not hints
        and _collection_exists(collections[0], settings)
    )

    if use_lc_multi:
        try:
            from langchain_classic.retrievers import MultiQueryRetriever
        except ImportError:
            try:
                from langchain_community.retrievers import MultiQueryRetriever
            except ImportError:
                logger.warning("rag_multi_query_unavailable")
                use_lc_multi = False

    if use_lc_multi:
        from langchain_openai import ChatOpenAI

        coll = collections[0]
        store = _get_vectorstore(coll, settings, openai_api_key=openai_api_key)
        from app.llm.copilot_llm_config import get_resolved_default_llm

        llm = ChatOpenAI(
            model=get_resolved_default_llm(settings),
            api_key=resolved_key,
            temperature=0,
        )
        base_retriever = store.as_retriever(search_kwargs={"k": search_k})
        mq = MultiQueryRetriever.from_llm(retriever=base_retriever, llm=llm)
        docs = mq.invoke(q)
        return [
            RAGChunk(
                id=str((d.metadata or {}).get("document_id", uuid.uuid4())),
                score=1.0,
                text=d.page_content,
                metadata=dict(d.metadata or {}),
            )
            for d in docs[:search_k]
        ]

    def search_all(search_query: str) -> list[RAGChunk]:
        jobs = [
            (
                coll,
                lambda c=coll, sq=search_query: _similarity_search_safe(
                    tenant_id,
                    c,
                    sq,
                    k=search_k,
                    settings=settings,
                    openai_api_key=openai_api_key,
                ),
            )
            for coll in collections
        ]
        if settings.rag_parallel_collection_search and len(jobs) > 1:
            batches = parallel_similarity_search(
                jobs, max_workers=settings.rag_parallel_max_workers
            )
        else:
            batches = [fn() for _, fn in jobs]
        return merge_and_rerank(
            batches,
            retrieve_k=search_k,
            llm_k=llm_k,
            min_score=settings.rag_min_score,
        )

    if hints and multi_query:
        batch_a = search_all(q)
        merged_q = f"{q}\n\n---\nContexto tenant (recall):\n{hints}"
        batch_b = search_all(merged_q)
        combined = deduplicate_chunks(batch_a + batch_b)
        combined.sort(key=lambda c: c.score, reverse=True)
        chunks = combined[:llm_k]
    elif hints and not multi_query:
        merged_q = f"{q}\n\n---\nContexto tenant (recall):\n{hints}"
        chunks = search_all(merged_q)
    else:
        chunks = search_all(q)

    return chunks


def _purge_sync(
    tenant_id: UUID,
    document_id: str,
    *,
    collection: str | None,
    settings: Settings,
) -> dict[str, Any]:
    from qdrant_client.http import models as qdrant_models

    from app.rag.collections import list_tenant_collections, normalize_rag_collection_hint

    client = build_qdrant_client(settings)
    doc_filter = qdrant_models.Filter(
        must=[
            qdrant_models.FieldCondition(
                key="document_id",
                match=qdrant_models.MatchValue(value=document_id),
            )
        ]
    )
    hint = normalize_rag_collection_hint(tenant_id, collection, settings)
    if hint:
        names = [_qdrant_collection_name(tenant_id, hint, settings)]
    else:
        names = list_tenant_collections(tenant_id, settings)
    if not names:
        names = [rag_collection_name(tenant_id, settings)]

    removed = 0
    for coll in names:
        if not _collection_exists(coll, settings):
            continue
        try:
            client.delete(
                collection_name=coll,
                points_selector=qdrant_models.FilterSelector(filter=doc_filter),
            )
            removed += 1
        except Exception as exc:
            logger.warning("rag_purge_collection_failed", collection=coll, error=str(exc))
    return {"tenant_id": str(tenant_id), "document_id": document_id, "collections_purged": removed}


class LangchainOpenAIRAG:
    """LangChain + OpenAI embeddings + Qdrant."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    async def purge(
        self,
        tenant_id: UUID,
        document_id: str,
        *,
        collection: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = await asyncio.to_thread(
            _purge_sync,
            tenant_id,
            document_id,
            collection=collection,
            settings=self.settings,
        )
        from app.cache.retrieval.middleware import on_rag_document_changed

        await on_rag_document_changed(
            tenant_id, document_id, collection=collection, metadata=metadata
        )
        return result

    async def ingest(self, tenant_id: UUID, document_id: str, text: str, **kwargs: Any) -> dict[str, Any]:
        result = await asyncio.to_thread(
            _ingest_sync,
            tenant_id,
            document_id,
            text,
            settings=self.settings,
            **kwargs,
        )
        from app.cache.retrieval.middleware import on_rag_document_changed

        await on_rag_document_changed(
            tenant_id,
            document_id,
            collection=kwargs.get("collection"),
            metadata=kwargs.get("metadata"),
        )
        return result

    async def retrieve(
        self,
        tenant_id: UUID,
        query: str,
        *,
        top_k: int = 8,
        collection: str | None = None,
        context_hints: str | None = None,
        multi_query: bool = True,
        **kwargs: Any,
    ):
        from app.cache.retrieval.manager import get_retrieval_cache
        from app.schemas.rag_retrieval import RagRetrievalOutcome

        settings = self.settings
        metadata_filters = dict(kwargs.get("metadata_filters") or {})
        retrieve_k = int(metadata_filters.get("retrieve_k") or settings.rag_retrieve_top_k)
        llm_k = int(metadata_filters.get("llm_k") or settings.rag_llm_top_k)
        if getattr(settings, "runtime_performance_enabled", True):
            from app.runtime_performance.pipeline import resolve_pipeline_plan

            plan = resolve_pipeline_plan(
                query,
                metadata_filters,
                settings=settings,
                base_retrieve_k=retrieve_k,
                base_llm_k=llm_k,
            )
            retrieve_k = plan.retrieve_k
            llm_k = plan.llm_k
            metadata_filters["pipeline_mode"] = plan.mode
            metadata_filters["retrieve_k"] = retrieve_k
            metadata_filters["llm_k"] = llm_k
        cache = get_retrieval_cache(settings)
        lookup = await cache.get(
            tenant_id,
            query,
            collection=collection,
            metadata_filters=metadata_filters,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
            openai_api_key=kwargs.get("openai_api_key"),
        )
        if lookup.hit and lookup.chunks is not None:
            from app.enterprise_optimization.cache_metrics import record_retrieval_cache_hit

            record_retrieval_cache_hit(
                hit=True,
                layer=str(lookup.cache_layer or lookup.hit_type or "exact"),
                settings=settings,
            )
            logger.info(
                "retrieval_cache_hit",
                hit_type=lookup.hit_type,
                layer=lookup.cache_layer,
                similarity=lookup.similarity_score,
                tier=lookup.reuse_tier,
                intent_cluster=lookup.intent_cluster,
            )
            return RagRetrievalOutcome(chunks=lookup.chunks, lookup=lookup)

        chunks = await asyncio.to_thread(
            _retrieve_sync,
            tenant_id,
            query,
            top_k=top_k,
            collection=collection,
            context_hints=context_hints,
            multi_query=multi_query,
            settings=settings,
            metadata_filters=metadata_filters,
            openai_api_key=kwargs.get("openai_api_key"),
        )

        if getattr(settings, "runtime_performance_enabled", True):
            from app.runtime_performance.metrics import record_cache_hit

            record_cache_hit(layer="retrieval", hit=False)

        await cache.set(
            tenant_id,
            query,
            chunks,
            collection=collection,
            metadata_filters=metadata_filters,
            retrieve_k=retrieve_k,
            llm_k=llm_k,
            openai_api_key=kwargs.get("openai_api_key"),
        )
        return RagRetrievalOutcome(chunks=chunks, lookup=lookup)
