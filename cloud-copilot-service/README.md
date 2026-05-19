# Cloud Copilot Service

Enterprise **AI Cloud Architect** microservice for the Conversys AI Platform.

## Capabilities

- Multi-tenant SaaS with **PostgreSQL RLS** (`tenant_id` on every table)
- **RAG** (Qdrant, hybrid/semantic retrieval, tenant metadata filters, hallucination guard)
- **AI agents** (VM, Terraform, FinOps, Security, Capacity, Kubernetes, GreenLake)
- **LangGraph** workflows + **CrewAI** orchestration
- **LiteLLM** model routing
- **Kafka** event bus (vm.provision.*, terraform.generated, cost.threshold, etc.)
- **OpenTelemetry** + Prometheus metrics
- Tool adapters: VMware, Proxmox, Kubernetes, Terraform CLI, Ansible, GreenLake, Billing API

## Architecture

```
┌─────────────┐     JWT (tenant_id, user_id, roles, permissions)
│  API Layer  │──── FastAPI /api/v1/*
└──────┬──────┘
       │
┌──────▼──────────────────────────────────────────┐
│  Services (ChatOrchestrator, TenantConfigEngine) │
└──────┬───────────────────┬──────────────────────┘
       │                   │
┌──────▼──────┐    ┌───────▼────────┐
│ RAG/Qdrant  │    │ LangGraph/Crew │
└─────────────┘    └───────┬────────┘
                           │
                    ┌──────▼──────┐
                    │    Tools    │
                    └─────────────┘
```

**Principles:** Clean Architecture, DDD, Hexagonal, async-first, SOLID.

**Grounding rule:** If RAG context is insufficient, the service responds:

> Não encontrei informações suficientes nos documentos recuperados.

Never invent infrastructure data.

## Project layout

| Path | Purpose |
|------|---------|
| `app/api/` | REST v1 (chat, terraform, provisioning, analysis, cost, RAG, tenant-config) |
| `app/agents/` | Specialized agents + `crew_orchestrator.py` |
| `app/workflows/` | LangGraph `cloud_graph.py` |
| `app/rag/` | Qdrant store, retriever, semantic chunking, collections |
| `app/prompts/` | Layered prompts (SYSTEM / TENANT / RAG / RUNTIME / USER) |
| `app/tools/` | Infrastructure tool wrappers |
| `app/security/` | RBAC, audit, PII masking, hallucination guard |
| `app/events/` | Kafka producer + event schemas |
| `app/telemetry/` | OTEL + Prometheus |
| `infra/docker/` | Dockerfile + docker-compose stack |
| `infra/k8s/` | Raw manifests (`cloud-copilot` namespace) |
| `infra/helm/cloud-copilot/` | Helm chart |
| `infra/postgres/` | Schema migration + RLS `init.sql` |
| `infra/terraform/examples/` | Terraform module stub |

## JWT example

```json
{
  "tenant_id": "550e8400-e29b-41d4-a716-446655440000",
  "user_id": "123",
  "roles": ["admin"],
  "permissions": ["cloud.provision", "chat:write"]
}
```

## Run locally

```bash
cd cloud-copilot-service
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8020
```

- Swagger: http://127.0.0.1:8020/docs  
- Health: `GET /health`  
- Metrics: `GET /metrics`

### Full stack (Docker)

```bash
cd infra/docker
docker compose up --build
```

## Kubernetes

```bash
kubectl apply -f infra/k8s/
# or
helm upgrade --install cloud-copilot infra/helm/cloud-copilot -n cloud-copilot --create-namespace
```

## RAG collections

Logical types (per tenant): `cloud_templates`, `cloud_runbooks`, `cloud_security`, `terraform_modules`, `vmware_docs`, `proxmox_docs`, `kubernetes_docs`, `greenlake_docs`, `finops_docs`.

Metadata on every vector: `tenant_id`, `provider`, `category`, `environment`.

## Integration with Conversys

- Deploy behind platform API gateway with shared JWT issuer
- Publish events to `cloud-copilot.events` for AI Ops workflows
- Ingest runbooks/Terraform modules via `POST /api/v1/rag/ingest`

## CI/CD

GitHub Actions at repo root: `.github/workflows/ci.yml`, `deploy-k8s.yml`.
