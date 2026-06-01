"""Proxy para adicionar produtos à cesta no marketplace Django."""

from __future__ import annotations

from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)


def _marketplace_base(settings: Settings) -> str:
    return (settings.marketplace_base_url or "http://127.0.0.1:8010").rstrip("/")


def _persist_token(settings: Settings) -> str | None:
    tok = settings.marketplace_chat_persist_token
    if not tok:
        return None
    return tok.get_secret_value()


async def add_product_to_cesta(
    *,
    cliente_id: int,
    catalogo_produto_id: int,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    token = _persist_token(s)
    if not token:
        raise RuntimeError("MARKETPLACE_CHAT_PERSIST_TOKEN nao configurado")

    url = f"{_marketplace_base(s)}/api/v1/copilot/fastapi/cesta/add/"
    body = {
        "cliente_id": int(cliente_id),
        "catalogo_produto_id": int(catalogo_produto_id),
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            url,
            json=body,
            headers={"X-Copilot-Persist-Token": token},
        )
    if resp.status_code >= 400:
        detail = resp.text[:500]
        try:
            data = resp.json()
            detail = data.get("detail") or data.get("error") or detail
        except Exception:
            pass
        raise RuntimeError(f"Falha ao adicionar à cesta: {detail}")
    data = resp.json()
    if isinstance(data, dict):
        from app.services.cliente_marketplace_context import clear_structured_context_cache

        clear_structured_context_cache(cliente_id)
    return data if isinstance(data, dict) else {"ok": True, "reply": str(data)}
