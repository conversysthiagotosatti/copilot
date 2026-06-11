import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

from config.db_utils import build_conversys_apps_database_config, build_sync_source_database_config

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-copilot-cloud-marketplace-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
FORCE_SCRIPT_NAME = os.getenv("FORCE_SCRIPT_NAME", "").strip().rstrip("/") or None
_PUBLIC_PREFIX = FORCE_SCRIPT_NAME or ""

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_filters",
    "rest_framework",
    "rest_framework_simplejwt",
    "clientes",
    "parametro",
    "cloud_marketplace_copilot",
]

MEDIA_URL = os.getenv("MEDIA_URL") or (
    f"{_PUBLIC_PREFIX}/media/" if _PUBLIC_PREFIX else "/media/"
)
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", BASE_DIR / "media"))

# Upload de documentos RAG no admin (deve ser >= cloud-copilot RAG_INGEST_MAX_FILE_MB)
_RAG_UPLOAD_MB = int(os.getenv("RAG_INGEST_MAX_FILE_MB", "100"))
_UPLOAD_LIMIT_BYTES = (_RAG_UPLOAD_MB + 5) * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = _UPLOAD_LIMIT_BYTES
FILE_UPLOAD_MAX_MEMORY_SIZE = _UPLOAD_LIMIT_BYTES

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Banco principal desta aplicacao (logs, configs, clientes espelhados, copilot)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("COPILOT_DB_NAME", "copilot_cloud_marketplace"),
        "USER": os.getenv("COPILOT_DB_USER", "postgres"),
        "PASSWORD": os.getenv("COPILOT_DB_PASSWORD", "copilot"),
        "HOST": os.getenv("COPILOT_DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("COPILOT_DB_PORT", "5432"),
    }
}

# Origem opcional para importar dados do monolito (ex.: historico_clientes) -> grava em default
_sync_source = build_sync_source_database_config()
if _sync_source:
    DATABASES["sync_source"] = _sync_source

# Banco do monólito (ambiente-conversys): leitura das tabelas cloud + marketplace para contexto do copilot
_conversys_apps = build_conversys_apps_database_config()
if _conversys_apps:
    DATABASES["conversys_apps"] = _conversys_apps

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = os.getenv("STATIC_URL") or (
    f"{_PUBLIC_PREFIX}/static/" if _PUBLIC_PREFIX else "/static/"
)
STATIC_ROOT = Path(os.getenv("STATIC_ROOT", BASE_DIR / "staticfiles"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES", "60"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.getenv("JWT_REFRESH_DAYS", "7"))),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# API Conversys (ambiente-conversys / historico_clientes_backend)
CONVERSYS_API_BASE_URL = os.getenv("CONVERSYS_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
CONVERSYS_API_PREFIX = os.getenv("CONVERSYS_API_PREFIX", "/api/v1")

# LLM opcional (se vazio, respostas orientadas por regras + contexto da API)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
# CSV: nomes em parametro_parametrocliente (case-insensitive) cujo valor e a chave OpenAI do cliente
OPENAI_API_KEY_PARAM_NAMES = os.getenv(
    "OPENAI_API_KEY_PARAM_NAMES",
    "OPENAI_API_KEY,openai_api_key,OpenAI API Key,OPEN_API_KEY",
)
# ParametroCliente: valor vira camada <SYSTEM> no cloud-copilot-service
COPILOT_SYSTEM_PROMPT_PARAM_NAMES = os.getenv(
    "COPILOT_SYSTEM_PROMPT_PARAM_NAMES",
    "COPILOT_SYSTEM_PROMPT,SYSTEM_PROMPT,System Prompt,prompt_sistema",
)
# LLM do copilot: provedor + família + versão (snapshot). OPENAI_MODEL = override legado.
COPILOT_LLM_PROVIDER = os.getenv("COPILOT_LLM_PROVIDER", "openai").strip().lower()
COPILOT_LLM_MODEL = os.getenv("COPILOT_LLM_MODEL", "gpt-4o-mini").strip()
COPILOT_LLM_VERSION = os.getenv("COPILOT_LLM_VERSION", "").strip() or None
# Vazio = monta a partir de COPILOT_LLM_PROVIDER + COPILOT_LLM_MODEL + COPILOT_LLM_VERSION
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip()
COPILOT_ENABLED = os.getenv("COPILOT_ENABLED", "true").lower() in ("1", "true", "yes")
COPILOT_MAX_TOKENS = int(os.getenv("COPILOT_MAX_TOKENS", "1024"))
# Quando True, permite incluir `llm_prompt` na resposta se o cliente enviar expose_llm_prompt (evite em prod sem necessidade).
COPILOT_ALLOW_LLM_PROMPT_IN_RESPONSE = os.getenv(
    "COPILOT_ALLOW_LLM_PROMPT_IN_RESPONSE",
    "true" if DEBUG else "false",
).lower() in ("1", "true", "yes")

# cloud-copilot-service (FastAPI): mesmo contexto RAG via POST /api/v1/rag/query
CLOUD_COPILOT_API_BASE_URL = os.getenv("CLOUD_COPILOT_API_BASE_URL", "").strip().rstrip("/")
CLOUD_COPILOT_TENANT_ID = os.getenv("CLOUD_COPILOT_TENANT_ID", "").strip()
CLOUD_COPILOT_JWT_HS256_SECRET = os.getenv("CLOUD_COPILOT_JWT_HS256_SECRET", "").strip()
CLOUD_COPILOT_SERVICE_USER_ID = os.getenv("CLOUD_COPILOT_SERVICE_USER_ID", "django-copilot").strip()
CLOUD_COPILOT_RAG_ENABLED = os.getenv("CLOUD_COPILOT_RAG_ENABLED", "true").lower() in ("1", "true", "yes")
CLOUD_COPILOT_RAG_TOP_K = int(os.getenv("CLOUD_COPILOT_RAG_TOP_K", "8"))
CLOUD_COPILOT_RAG_COLLECTION = os.getenv("CLOUD_COPILOT_RAG_COLLECTION", "").strip() or None
# Enriquecimento da consulta RAG: dicas do snapshot (VMs, catalogo, etc.) + segunda passada no vector store
CLOUD_COPILOT_RAG_CONTEXT_HINTS_ENABLED = os.getenv(
    "CLOUD_COPILOT_RAG_CONTEXT_HINTS_ENABLED", "true"
).lower() in ("1", "true", "yes")
CLOUD_COPILOT_RAG_MULTI_QUERY = os.getenv("CLOUD_COPILOT_RAG_MULTI_QUERY", "true").lower() in (
    "1",
    "true",
    "yes",
)
CLOUD_COPILOT_RAG_HINTS_MAX_CHARS = int(os.getenv("CLOUD_COPILOT_RAG_HINTS_MAX_CHARS", "6000"))
CLOUD_COPILOT_HTTP_TIMEOUT = float(os.getenv("CLOUD_COPILOT_HTTP_TIMEOUT", "20"))

# Persistencia de chats do FastAPI em CopilotSession/Message/Trace/AuditLog
COPILOT_FASTAPI_PERSIST_TOKEN = os.getenv("COPILOT_FASTAPI_PERSIST_TOKEN", "").strip()
COPILOT_DEFAULT_CLIENTE_ID = int(os.getenv("COPILOT_DEFAULT_CLIENTE_ID", "1") or "1")

# Agente de crédito (marketplace via copilot)
CREDIT_AGENT_ENABLED = os.getenv("CREDIT_AGENT_ENABLED", "true").lower() in ("1", "true", "yes")
CREDIT_AGENT_REQUIRE_CONFIRMATION = os.getenv(
    "CREDIT_AGENT_REQUIRE_CONFIRMATION", "true"
).lower() in ("1", "true", "yes")
CREDIT_AGENT_MAX_AMOUNT = float(os.getenv("CREDIT_AGENT_MAX_AMOUNT", "100000"))
CREDIT_AGENT_USE_API_FIRST = os.getenv("CREDIT_AGENT_USE_API_FIRST", "true").lower() in (
    "1",
    "true",
    "yes",
)

# Agente de controle de máquinas (ligar/desligar/reiniciar/SSH)
MACHINE_AGENT_ENABLED = os.getenv("MACHINE_AGENT_ENABLED", "true").lower() in ("1", "true", "yes")
MACHINE_AGENT_REQUIRE_CONFIRMATION = os.getenv(
    "MACHINE_AGENT_REQUIRE_CONFIRMATION", "true"
).lower() in ("1", "true", "yes")
MACHINE_SSH_DEFAULT_USER = os.getenv("MACHINE_SSH_DEFAULT_USER", "root")
MORPHEUS_API_BASE_URL = os.getenv("MORPHEUS_API_BASE_URL", "").strip().rstrip("/")
MORPHEUS_API_TOKEN = os.getenv("MORPHEUS_API_TOKEN", "").strip()
MORPHEUS_API_TIMEOUT = float(os.getenv("MORPHEUS_API_TIMEOUT", "45"))

# AI Observability (agentes, LLM via sync marketplace)
OBSERVABILITY_ENABLED = os.getenv("OBSERVABILITY_ENABLED", "true").lower() in ("1", "true", "yes")
OBSERVABILITY_BASE_URL = os.getenv("OBSERVABILITY_BASE_URL", "http://127.0.0.1:8030").strip()

STATICFILES_DIRS = [BASE_DIR / "static"]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
