"""RAG ingest/query schemas."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RAGChunk(BaseModel):
    id: str
    score: float
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class RAGQueryRequest(BaseModel):
    tenant_id: UUID
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=50)
    collection: str | None = None
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Filters: module, provider, environment, document_type, tags",
    )
    # Chave do tenant (ex.: ParametroCliente no Django); nao logar em producao.
    openai_api_key: str | None = Field(default=None, min_length=8, max_length=512)
    # Dicas do orquestrador (ex.: nomes de VMs, catalogo) — melhora recall sem substituir a pergunta.
    context_hints: str | None = Field(default=None, max_length=8000)
    # True: duas buscas (query pura + query+hints) e fusao por melhor score. False: uma busca com texto mesclado.
    multi_query: bool = Field(default=True)


class RAGQueryResponse(BaseModel):
    tenant_id: UUID
    chunks: list[RAGChunk]
    sufficient: bool
    vector_backend: str | None = None


class RAGExploreRequest(BaseModel):
    tenant_id: UUID
    query: str = Field(default="*", min_length=0, max_length=2000)
    collection: str | None = None
    document_id: str | None = Field(default=None, max_length=256)
    top_k: int = Field(default=32, ge=1, le=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    openai_api_key: str | None = Field(default=None, min_length=8, max_length=512)


class RAGExploreResponse(BaseModel):
    tenant_id: UUID
    collection: str | None = None
    document_id: str | None = None
    chunks: list[RAGChunk] = Field(default_factory=list)
    mode: str = "semantic"
    vector_backend: str | None = None


class RAGPurgeRequest(BaseModel):
    tenant_id: UUID
    document_id: str = Field(min_length=1)
    collection: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RAGIngestRequest(BaseModel):
    tenant_id: UUID
    document_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    collection: str | None = None
    openai_api_key: str | None = Field(default=None, min_length=8, max_length=512)
    # Chunking: semantic (default) | context | fixed
    chunk_strategy: Literal["semantic", "context", "fixed"] = Field(default="semantic")
    max_chunk_chars: int = Field(default=900, ge=200, le=8000)
    chunk_overlap: int = Field(default=80, ge=0, le=500)


class RAGIngestJsonRequest(BaseModel):
    """Registro JSON do sistema: convertido em texto e indexado no RAG."""

    tenant_id: UUID
    document_id: str = Field(min_length=1)
    cliente_id: int = Field(ge=1, description="ID do cliente Conversys (filtro e metadados).")
    module: str = Field(min_length=1, description="cloud | marketplace | both")
    payload: Any = Field(description="Corpo JSON do registro gerado pelo sistema (objeto ou lista).")
    titulo: str | None = Field(default=None, max_length=255)
    record_id: str | None = Field(default=None, max_length=128)
    collection: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    openai_api_key: str | None = Field(default=None, min_length=8, max_length=512)
    chunk_strategy: Literal["semantic", "context", "fixed"] = Field(default="context")
    max_chunk_chars: int = Field(default=900, ge=200, le=8000)
    chunk_overlap: int = Field(default=80, ge=0, le=500)
