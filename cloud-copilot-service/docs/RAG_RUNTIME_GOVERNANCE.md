# Enterprise AI Runtime Governance (RAG)

## Problem

Self-referencing retrieval (chat history, LLM outputs indexed as RAG) causes groundedness collapse and recursive hallucination.

## Solution

Knowledge isolation via governed Qdrant logical collections, mandatory chunk metadata, retrieval policies, post-filtering, authority reranking, and strict Judge enforcement.

## Logical collections

| Collection | Grounding | Priority |
|------------|-----------|----------|
| `official_docs` | yes | 1.0 |
| `enterprise_docs` | yes | 0.95 |
| `architecture_guides` | yes | 0.95 |
| `product_catalog` | yes | 0.8 |
| `conversation_memory` | no | 0.2 |
| `chat_history` | no | 0.1 |
| `generated_responses` | no | 0.0 |

Physical name: `{QDRANT_COLLECTION_PREFIX}_{tenant_hex}__{logical}`.

## Retrieval pipeline

1. `select_collections(intent)` — architecture intents search knowledge + catalog only.
2. Hybrid semantic + BM25 (existing premium path).
3. `filter_generated_content` — drops `generated_by_ai` and memory collections.
4. `rerank_chunks` — authority-weighted score.
5. `filter_low_authority` — policy `min_authority_score`.

## Ingest governance

- Blocks: assistant outputs, chat, `generated_by_ai=true`, memory collections.
- Enriches every chunk with `allow_grounding`, `authority_score`, `governance_collection`, etc.

## Judge (when `RAG_GOVERNANCE_ENABLED=true`)

- Groundedness &lt; `RAG_GOVERNANCE_GROUNDEDNESS_MINIMUM` (default 0.7) → regenerate with grounding-only retrieval.
- Hallucination risk &gt; `RAG_GOVERNANCE_HALLUCINATION_MAXIMUM` (default 0.2) → block response.

## Configuration

```env
RAG_GOVERNANCE_ENABLED=true
RAG_GOVERNANCE_GROUNDEDNESS_MINIMUM=0.7
RAG_GOVERNANCE_HALLUCINATION_MAXIMUM=0.2
```

## Observability

- Prometheus metrics: `cloud_copilot_rag_governance_*`, `cloud_copilot_judge_decisions_total`
- Grafana: `infra/grafana/dashboards/rag-runtime-governance.json`
- Alerts: `infra/prometheus/rag-governance-alerts.yml`

## Re-ingest

After enabling governance, reprocess marketplace JSON and documents so chunks carry `governance_version=1` and land in logical collections (`enterprise_docs`, `official_docs`, etc.).
