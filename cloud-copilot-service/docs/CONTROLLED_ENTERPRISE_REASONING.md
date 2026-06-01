# Controlled Enterprise Reasoning RAG

Incremental governance layer that reduces **overblocking** for architecture, sizing, and recommendations while preserving strict factual mode and high-tier hallucination blocks.

## Enable

```env
CONTROLLED_REASONING_ENABLED=true
CONTROLLED_REASONING_APPEND_FOOTER=true
```

Disable without removing code: `CONTROLLED_REASONING_ENABLED=false`

## Response types

| Type | Groundedness min | Hallucination max | Reasoning |
|------|------------------|-------------------|-----------|
| factual | 0.85 | 0.10 | No |
| architecture | 0.45 | 0.45 | Yes |
| sizing | 0.50 | 0.40 | Yes |
| recommendation | 0.40 | 0.50 | Yes |

Classifier: `app/controlled_reasoning/classifier.py`

## Flow

```
Query → classify_response_type → prompt (dual mode) → RAG → LLM
→ Fast Judge V2 / Deep Judge (type-aware thresholds)
→ apply_controlled_enforcement (smart approval)
→ optional footer (confidence + governance note)
```

## Hallucination tiers

- **LOW** — best practice / architectural inference (allowed in architecture mode)
- **MEDIUM** — estimated sizing (caution)
- **HIGH** — fake metrics, invented specs, hard claims about user environment → **always block**

## Integration points

- `enterprise_optimization/enforcement.py` — delegates to controlled enforcement when enabled
- `enterprise_optimization/judge_fast.py` — Judge V2 heuristics
- `judge/orchestrator.py` — type-aware thresholds
- `services/chat_orchestrator.py` — classification, prompts, footer, regeneration

## Observability

- Metrics: `cloud_copilot_controlled_*`
- Dashboard: `infra/grafana/dashboards/controlled-enterprise-reasoning.json`
- Alerts: `infra/prometheus/controlled-reasoning-alerts.yml`
