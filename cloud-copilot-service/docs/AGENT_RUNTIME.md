# Enterprise Agent Runtime (LangGraph)

Distributed multi-agent orchestration for Conversys Copilot.

## Architecture

```
User → Intent → Security → Planner → [RAG] → FinOps → [Approval] → Tools → Validation → Observability → Audit → Response
```

## API

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/runtime/execute` | Run workflow |
| POST | `/api/v1/runtime/approvals/{id}/decide` | Approve/reject |
| GET | `/api/v1/runtime/approvals/pending` | List pending |
| GET | `/api/v1/runtime/workflows/{id}` | Status |

## Risk policy

| Risk | Behavior |
|------|----------|
| low | auto execute |
| medium | validate |
| high | approval required |
| critical | block |

## Persistence

- PostgreSQL: `agent_runtime_*` tables (migration `003_agent_runtime.sql`)
- Redis: workflow state cache `runtime:wf:{tenant}:{workflow_id}`
- LangGraph: in-memory checkpointer + interrupt before `tools`

## Celery (optional)

```env
CELERY_ENABLED=true
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
```

Worker: `celery -A app.runtime.celery_app.celery_app worker -Q agent_runtime`

## Multi-tenant

Every state carries `tenant_id`, `user_id`, `session_id`, `workflow_id`, `trace_id`. Cross-tenant access is denied in security and tool agents.
