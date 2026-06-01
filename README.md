# Conversys Copilot

Plataforma de copilot em nuvem com marketplace multi-tenant, serviço de chat/RAG, camada de intent e observabilidade.

## Repositório

| Serviço | Pasta | Porta dev |
|---------|-------|-----------|
| Marketplace (Django) | `copilot-cloud-marketplace/` | 8010 |
| Cloud Copilot (FastAPI) | `cloud-copilot-service/` | 8020 |
| AI Observability | `ai-observability/` | 8030 |

## Pré-requisitos

- Python 3.12+
- PostgreSQL
- Redis (opcional, conforme `.env`)

## Configuração rápida

1. Copie os arquivos de exemplo em cada serviço:
   - `copilot-cloud-marketplace/.env.example` → `.env`
   - `cloud-copilot-service/.env.example` → `.env`
   - `ai-observability/.env.example` → `.env`

2. Instale dependências e rode migrações no marketplace (Django).

3. Inicie os três serviços nas portas acima.

## Observabilidade

Dashboard: `http://127.0.0.1:8030/dashboard`  
Relatórios executivo, gerencial e operacional com exportação em PDF.

## Agent Runtime (LangGraph)

Orquestração multi-agente enterprise no `cloud-copilot-service`:

- API: `POST /api/v1/runtime/execute`
- Documentação: `cloud-copilot-service/docs/AGENT_RUNTIME.md`
- Grafana: `cloud-copilot-service/infra/grafana/dashboards/agent-runtime.json`

## CI

Workflows em `.github/workflows/` (lint, testes e deploy K8s).

## Licença

Uso interno Conversys — consulte a equipe para distribuição.
