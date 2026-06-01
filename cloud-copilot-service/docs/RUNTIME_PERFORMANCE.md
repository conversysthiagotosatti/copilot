# Runtime Performance Layer

Enterprise latency optimization over existing RAG governance, controlled reasoning, and Judge — **nothing removed**, only fast/deep routing.

## Enable

```env
RUNTIME_PERFORMANCE_ENABLED=true
RUNTIME_PERF_DEEP_JUDGE_ON_DEMAND=true
RUNTIME_PERF_MAX_REGENERATIONS=1
RUNTIME_PERF_FAST_MAX_CHUNKS=4
RUNTIME_PERF_FAST_MAX_TOKENS=4000
```

Disable: `RUNTIME_PERFORMANCE_ENABLED=false`

## Pipelines

| Mode | When | Retrieve K | Hybrid | Cross-encoder | Judge |
|------|------|------------|--------|---------------|-------|
| **fast** | Short/simple queries | 3–4 | Off | Off | Fast V3 + deep on-demand |
| **deep** | Complex architecture / long | 6–8 | On | On | Full fast + async deep |

Classifier: `app/runtime_performance/complexity.py`

## Flow

```
Query → complexity (fast/deep) → pipeline plan → cached retrieval
→ early authority filter → lightweight rerank / MMR
→ governance + enterprise optimize → LLM
→ Fast Judge V3 (fast) or V2 (deep) → response
→ Deep Judge async (only if on-demand policy triggers)
```

## Deep Judge on-demand

Skipped when fast pipeline approved with low hallucination risk. Always runs on block/regenerate/high risk.

## Observability

- Metrics: `cloud_copilot_runtime_perf_*`
- Dashboard: `infra/grafana/dashboards/runtime-performance.json`
- Alerts: `infra/prometheus/runtime-performance-alerts.yml`
