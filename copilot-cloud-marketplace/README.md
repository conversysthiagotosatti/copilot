# Copilot Cloud + Marketplace (Django + DRF)

Servico **Python/Django** com **PostgreSQL dedicado** para **logs**, **traces**, **sessoes** e **configuracoes** do copilot dos modulos **Cloud** e **Marketplace**, integrado as APIs do projeto [ambiente-conversys](C:\projetos\ambiente-conversys) (`historico_clientes_backend`).

## Arquitetura

- **Este servico:** persiste conversas, configs e auditoria no banco `copilot_cloud_marketplace`.
- **ambiente-conversys:** fonte de verdade de VMs, catalogo, saldo e cesta (`/api/v1/cloud/*`, `/api/v1/marketplace/*`).
- O JWT do usuario e repassado nas chamadas HTTP ao Conversys (mesmo token do login `novo_login`).

## Banco de dados

```powershell
cd copilot-cloud-marketplace
Copy-Item .env.example .env
.\scripts\setup-venv.ps1
.\.venv\Scripts\Activate.ps1
.\scripts\create-database.ps1 -PostgresPassword "SENHA_POSTGRES"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8010
```

> Use `py -3.12` se o comando `python` no PATH apontar para a Microsoft Store. A venv ja criada fica em `.venv\` (Python 3.12.7).

**Execucao local apenas** — nao e necessario Docker.

## Painel de administracao (`/admin/`)

```powershell
.\scripts\create-admin.ps1
python manage.py runserver 8010
```

Abra **http://127.0.0.1:8010/admin/** e entre com o superusuario.

## Teste de prompts (playground)

Com o servidor em execucao, abra **http://127.0.0.1:8010/playground/**.

1. Informe `cliente_id` e envie prompts — processamento **local** via `POST /playground/chat/` (sem JWT da API REST).
2. Opcional: em **Avançado**, marque contexto remoto e cole o `access` do `novo_login` do Conversys.

| Secao | Conteudo |
|--------|----------|
| **Clientes** | Clientes, paises, UFs, cidades; parametros do cliente inline |
| **Parametros** | Parametros por cliente (`parametro_parametrocliente`) |
| **Copilot** | Config por cliente, sessoes/mensagens, traces, logs de auditoria |

## APIs (DRF) — prefixo `/api/v1/`

| Metodo | Rota | Descricao |
|--------|------|-----------|
| GET | `/health/` | Status do servico |
| POST | `/auth/token/` | JWT local (admin Django) |
| POST | `/copilot/cloud-marketplace/chat/` | Chat (contexto Conversys + regras/LLM) |
| GET | `/copilot/cloud-marketplace/context/?cliente_id=1&module=both` | Snapshot de VMs + marketplace |
| CRUD | `/copilot/config/` | Config por `cliente_id` |
| GET | `/copilot/sessions/?cliente_id=1` | Historico de sessoes |
| GET | `/copilot/traces/?cliente_id=1` | Telemetria |
| GET | `/copilot/logs/?cliente_id=1` | Audit log |

### Exemplo de chat (use JWT do Conversys ou do admin local)

```http
POST http://127.0.0.1:8010/api/v1/copilot/cloud-marketplace/chat/
Authorization: Bearer <access>
Content-Type: application/json

{
  "message": "Qual meu saldo no marketplace e quantas VMs tenho?",
  "cliente_id": 1,
  "module": "both",
  "use_conversys_engine": false
}
```

Com `"use_conversys_engine": true`, delega ao motor existente `POST /api/v1/cloud/copilot/chat/` do ambiente-conversys.

## Variaveis de ambiente

Ver `.env.example`. Principais:

- `COPILOT_DB_*` — Postgres deste servico
- `CONVERSYS_API_BASE_URL` — ex. `http://127.0.0.1:8000`
- `OPENAI_API_KEY` — opcional; sem chave, respostas por regras + contexto API

## Tabelas espelhadas do ambiente-conversys

| Tabela Postgres | Modelo Django | App |
|-----------------|---------------|-----|
| `clientes_cliente` | `Cliente` | `clientes` |
| `clientes_pais` | `Pais` | `clientes` |
| `clientes_unidadefederacao` | `UnidadeFederacao` | `clientes` |
| `clientes_cidade` | `Cidade` | `clientes` |
| `parametro_parametrocliente` | `ParametroCliente` | `parametro` |

APIs DRF adicionais:

- `GET/POST /api/v1/clientes/`
- `GET/POST /api/v1/parametros-cliente/?cliente=1`

### Banco da aplicacao

Tudo roda em **`copilot_cloud_marketplace`** (`COPILOT_DB_*` no `.env`).

### Importar clientes do monolito (opcional)

Se os dados ainda estao em `historico_clientes`, importe para `copilot_cloud_marketplace`:

```env
SYNC_SOURCE_DATABASE_URL=postgresql://postgres:123@127.0.0.1:5432/historico_clientes
```

```powershell
python manage.py sync_from_conversys
```

Se os dados ja foram importados, nao precisa configurar `SYNC_SOURCE_*`.

## Modelos do copilot (Postgres)

- `CopilotTenantConfig` — prompt, modulo, flags por cliente
- `CopilotSession` / `CopilotMessage` — historico de chat
- `CopilotTrace` — latencia, intent, endpoint
- `CopilotAuditLog` — log operacional
