"""HTTP client para APIs de fine-tuning no copilot-cloud-marketplace."""

from __future__ import annotations

from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)


def _base_url(settings: Settings) -> str:
    return (settings.marketplace_base_url or "http://127.0.0.1:8010").rstrip("/")


def _headers(settings: Settings) -> dict[str, str]:
    token = ""
    if settings.marketplace_chat_persist_token:
        token = settings.marketplace_chat_persist_token.get_secret_value()
    return {"X-Copilot-Persist-Token": token, "Content-Type": "application/json"}


async def fetch_training_examples(
    cliente_id: int,
    *,
    approved_only: bool = True,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/examples/"
    params = {"cliente_id": cliente_id, "approved_only": "1" if approved_only else "0"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.get(url, params=params, headers=_headers(s))
        r.raise_for_status()
        data = r.json()
    return list(data.get("examples") or [])


async def fetch_jsonl_dataset(cliente_id: int, *, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/examples/"
    params = {"cliente_id": cliente_id, "format": "jsonl"}
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.get(url, params=params, headers=_headers(s))
        r.raise_for_status()
        return r.text


async def submit_feedback(
    *,
    cliente_id: int,
    user_prompt: str,
    ideal_assistant: str,
    system_prompt: str = "",
    rating: int | None = None,
    approved: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/feedback/"
    body = {
        "cliente_id": cliente_id,
        "user_prompt": user_prompt,
        "ideal_assistant": ideal_assistant,
        "system_prompt": system_prompt,
        "rating": rating,
        "approved": approved,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(url, json=body, headers=_headers(s))
        r.raise_for_status()
        return r.json()


async def get_active_fine_tuned_model(
    cliente_id: int,
    *,
    settings: Settings | None = None,
) -> str | None:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/model/"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(url, params={"cliente_id": cliente_id}, headers=_headers(s))
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
    model = (data.get("fine_tuned_model") or "").strip()
    return model or None


async def create_local_job_record(
    *,
    cliente_id: int,
    base_model: str,
    examples_count: int,
    hyperparameters: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> int:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/jobs/"
    body = {
        "cliente_id": cliente_id,
        "base_model": base_model,
        "examples_count": examples_count,
        "hyperparameters": hyperparameters or {},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.put(url, json=body, headers=_headers(s))
        r.raise_for_status()
        return int(r.json()["id"])


async def sync_job_record(
    job_id: int,
    *,
    openai_job_id: str | None = None,
    training_file_id: str | None = None,
    status: str | None = None,
    fine_tuned_model: str | None = None,
    error_message: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/jobs/"
    body: dict[str, Any] = {"job_id": job_id}
    if openai_job_id is not None:
        body["openai_job_id"] = openai_job_id
    if training_file_id is not None:
        body["training_file_id"] = training_file_id
    if status is not None:
        body["status"] = status
    if fine_tuned_model is not None:
        body["fine_tuned_model"] = fine_tuned_model
    if error_message is not None:
        body["error_message"] = error_message
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(url, json=body, headers=_headers(s))
        r.raise_for_status()
        return r.json()


async def activate_fine_tuned_model(
    cliente_id: int,
    fine_tuned_model: str,
    *,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    url = f"{_base_url(s)}/api/copilot/fastapi/finetune/model/"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            url,
            json={"cliente_id": cliente_id, "fine_tuned_model": fine_tuned_model},
            headers=_headers(s),
        )
        r.raise_for_status()
