# Enterprise Runtime Optimization Layer

Incremental optimization over existing RAG governance, Judge, retrieval cache, and compression.

## Enable / disable

```env
RUNTIME_ENTERPRISE_OPTIMIZATION_ENABLED=true
RUNTIME_ASYNC_DEEP_JUDGE_ENABLED=true
RUNTIME_HARD_ENFORCEMENT_ENABLED=true
RUNTIME_QUERY_EXPANSION_ENABLED=true
RUNTIME_DYNAMIC_TOP_K_ENABLED=true
```

Set `RUNTIME_ENTERPRISE_OPTIMIZATION_ENABLED=false` to restore prior behavior without removing code.

## Components

| Module | Role |
|--------|------|
| `app/enterprise_optimization/context_optimizer.py` | Dedup + authority rerank + compression after governance |
| `app/enterprise_optimization/top_k.py` | Governance-aware dynamic top-k |
| `app/enterprise_optimization/query_expansion.py` | Keyword expansion (no extra LLM) |
| `app/enterprise_optimization/judge_fast.py` | Fast judge <500ms (heuristic groundedness) |
| `app/enterprise_optimization/judge_async.py` | Response first, deep judge async |
| `app/enterprise_optimization/enforcement.py` | Hard block/regenerate thresholds |
| `app/enterprise_optimization/low_confidence.py` | Safe refusal when retrieval weak |
| `app/enterprise_optimization/retrieval_boost.py` | Authority weighting post-hybrid search |
| `app/enterprise_optimization/token_budget_manager.py` | Authority-prioritized token budget |
| `app/enterprise_optimization/regeneration.py` | Enterprise regeneration wrapper |
| `app/enterprise_optimization/cache_metrics.py` | Cache hit metrics bridge |

## Flow

```
RAG pipeline → governance → enterprise optimize chunks
→ build context (+ attribution) → LLM
→ Fast Judge (sync) → user response
→ Deep Judge (async, telemetry)
```

## Metrics

- `cloud_copilot_runtime_*` — compression, dedup, top-k, judge fast, regeneration
- Grafana: `infra/grafana/dashboards/runtime-enterprise-optimization.json`
- Alerts: `infra/prometheus/runtime-enterprise-alerts.yml`

## Smaller chunks (incremental ingest only)

```env
RUNTIME_OPTIMIZED_CHUNKING_ON_INGEST=true
RUNTIME_OPTIMIZED_CHUNK_CHARS=450
RUNTIME_OPTIMIZED_CHUNK_OVERLAP=50
```

Does not reindex existing vectors automatically.
