# RAG Premium — Arquitetura de Ingestão e Retrieval

Pipeline enterprise para o **cloud-copilot-service** (FastAPI + Qdrant + LangChain).

## Fluxo de ingestão

```
Documento
  → Parsing estrutural (headings / seções)
  → Limpeza semântica
  → Chunking semântico (similaridade entre parágrafos)
  → Parent/Child hierárquico
  → Enriquecimento de metadata
  → Embeddings (contextualizados)
  → Indexação Qdrant (child + parent opcional)
```

## Fluxo de retrieval

```
Query
  → Busca densa Qdrant (filtro chunk_level=child)
  → Hybrid search (dense + BM25 + keyword RRF)
  → Reranking (cross-encoder opcional / semantic rerank)
  → Parent context injection
  → Compressão semântica
  → LLM
```

## Módulos

| Caminho | Responsabilidade |
|---------|------------------|
| `app/rag/premium_chunking/` | Engine semântica, parent/child, breadcrumbs |
| `app/rag/ingestion/` | Pipeline e indexer Qdrant |
| `app/rag/embedding_providers/` | Factory de embeddings |
| `app/rag/retrieval/` | Filtro child, hybrid, parent context |
| `app/rag/reranking/` | Cross-encoder + fallback |
| `app/rag/compression/` | Dedup e poda semântica |

## Variáveis de ambiente

| Variável | Default | Descrição |
|----------|---------|-----------|
| `RAG_PREMIUM_INGEST_ENABLED` | `true` | Ativa ingestão premium |
| `RAG_SEMANTIC_CHUNK_SIMILARITY_THRESHOLD` | `0.82` | Limiar cosine (0.78–0.85) |
| `RAG_PREMIUM_PARENT_MAX_CHARS` | `20000` | Teto do parent |
| `RAG_PREMIUM_CHILD_MAX_CHARS` | `2800` | Teto do child |
| `RAG_PREMIUM_RETRIEVAL_ENABLED` | `true` | Busca só em children |
| `RAG_CROSS_ENCODER_RERANK_ENABLED` | `false` | bge-reranker (requer deps) |

## Chunk metadata

Cada ponto indexado inclui: `chunk_id`, `parent_id`, `document_id`, `section`, `title`, `summary`, `keywords`, `tags`, `chunk_level`, `parent_content` (children), `contextualized_content` no vetor.

## Estratégias legadas

`chunk_strategy=fixed` ainda usa `chunking.py` (legado). Demais estratégias (`semantic`, `context`) usam o pipeline premium quando `RAG_PREMIUM_INGEST_ENABLED=true`.

## Próximos passos

- Sparse vectors nativos no Qdrant
- Provider BGE-M3 (`RAG_EMBEDDING_PROVIDER=bge`)
- Workers assíncronos / filas para batch ingest
- Parsers PDF/HTML/DOCX dedicados (`app/rag/parsers/`)
