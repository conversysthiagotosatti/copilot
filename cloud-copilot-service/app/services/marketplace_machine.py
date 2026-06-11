"""Agente de controle de máquinas via copilot-cloud-marketplace."""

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


async def try_machine_interact(
    *,
    message: str,
    cliente_id: int,
    external_session_id: str,
    module: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    s = settings or get_settings()
    if not getattr(s, "machine_agent_enabled", True):
        return None
    token = _persist_token(s)
    if not token:
        logger.debug("machine_interact_skipped", reason="no_persist_token")
        return None

    url = f"{_marketplace_base(s)}/api/v1/copilot/fastapi/machines/interact/"
    body: dict[str, Any] = {
        "message": message,
        "cliente_id": int(cliente_id),
        "external_session_id": external_session_id,
    }
    if module:
        body["module"] = module

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                url,
                json=body,
                headers={"X-Copilot-Persist-Token": token},
            )
    except httpx.HTTPError as exc:
        logger.warning("machine_interact_http_error", error=str(exc))
        return None

    if resp.status_code == 204:
        return None
    if resp.status_code >= 400:
        logger.warning("machine_interact_failed", status=resp.status_code, body=resp.text[:500])
        return None
    data = resp.json()
    if data.get("handled"):
        return data
    return None


async def confirm_machine(
    *,
    cliente_id: int,
    external_session_id: str,
    session_id: int | None = None,
    confirm_token: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    token = _persist_token(s)
    if not token:
        raise RuntimeError("MARKETPLACE_CHAT_PERSIST_TOKEN nao configurado")

    url = f"{_marketplace_base(s)}/api/v1/copilot/fastapi/machines/confirm/"
    body: dict[str, Any] = {
        "cliente_id": int(cliente_id),
        "external_session_id": external_session_id,
    }
    if session_id is not None:
        body["session_id"] = session_id
    if confirm_token:
        body["confirm_token"] = confirm_token

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(
            url,
            json=body,
            headers={"X-Copilot-Persist-Token": token},
        )
    resp.raise_for_status()
    return resp.json()


async def cancel_machine(
    *,
    cliente_id: int,
    external_session_id: str,
    session_id: int | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    token = _persist_token(s)
    if not token:
        raise RuntimeError("MARKETPLACE_CHAT_PERSIST_TOKEN nao configurado")

    url = f"{_marketplace_base(s)}/api/v1/copilot/fastapi/machines/cancel/"
    body: dict[str, Any] = {
        "cliente_id": int(cliente_id),
        "external_session_id": external_session_id,
    }
    if session_id is not None:
        body["session_id"] = session_id

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(
            url,
            json=body,
            headers={"X-Copilot-Persist-Token": token},
        )
    resp.raise_for_status()
    return resp.json()
