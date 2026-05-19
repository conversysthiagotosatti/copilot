"""Monta conexao opcional de ORIGEM para importacao (sync), separada do banco da aplicacao."""

from __future__ import annotations

import os
from urllib.parse import unquote, urlparse


def _postgres_config_from_url(url: str) -> dict:
    if url.startswith("postgresql+asyncpg://"):
        url = "postgresql://" + url[len("postgresql+asyncpg://") :]
    elif url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]

    parsed = urlparse(url)
    db_name = (parsed.path or "").lstrip("/")
    if not db_name:
        raise ValueError("URL sem nome do banco no path.")

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(db_name),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "127.0.0.1",
        "PORT": str(parsed.port or 5432),
    }


def build_conversys_apps_database_config() -> dict | None:
    """
    Banco do monólito ambiente-conversys (tabelas cloud + marketplace) — somente leitura no copilot.

    CONVERSYS_APPS_DATABASE_URL (prioridade) ou, se vazio, reutiliza SYNC_SOURCE_DATABASE_URL /
    CONVERSYS_DATABASE_URL (mesmo banco onde estão `cloud_*`, `SaldoCliente`, etc.).
    """
    url = (os.getenv("CONVERSYS_APPS_DATABASE_URL") or "").strip()
    if not url:
        url = (
            os.getenv("SYNC_SOURCE_DATABASE_URL")
            or os.getenv("CONVERSYS_DATABASE_URL")
            or ""
        ).strip()
    if not url:
        return None
    return _postgres_config_from_url(url)


def build_sync_source_database_config() -> dict | None:
    """
    Banco de ORIGEM para `manage.py sync_from_conversys` (geralmente historico_clientes).

    Nao confundir com o banco da aplicacao (default = COPILOT_DB_NAME = copilot_cloud_marketplace).

    Aceita SYNC_SOURCE_DATABASE_URL ou SYNC_SOURCE_DB_*.
    Legado: CONVERSYS_DATABASE_URL / CONVERSYS_DB_* ainda funcionam.
    """
    url = (
        os.getenv("SYNC_SOURCE_DATABASE_URL")
        or os.getenv("CONVERSYS_DATABASE_URL")
        or ""
    ).strip()

    if url:
        return _postgres_config_from_url(url)

    db_name = (
        os.getenv("SYNC_SOURCE_DB_NAME")
        or os.getenv("CONVERSYS_DB_NAME")
        or ""
    ).strip()
    if not db_name:
        return None

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": db_name,
        "USER": os.getenv("SYNC_SOURCE_DB_USER") or os.getenv("CONVERSYS_DB_USER", "postgres"),
        "PASSWORD": os.getenv("SYNC_SOURCE_DB_PASSWORD") or os.getenv("CONVERSYS_DB_PASSWORD", ""),
        "HOST": os.getenv("SYNC_SOURCE_DB_HOST") or os.getenv("CONVERSYS_DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("SYNC_SOURCE_DB_PORT") or os.getenv("CONVERSYS_DB_PORT", "5432"),
    }
