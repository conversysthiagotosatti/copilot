"""OpenAI fine-tuning API (upload JSONL + create job + poll status)."""

from __future__ import annotations

import io
from typing import Any

import httpx

from app.config.logging import get_logger

logger = get_logger(__name__)

OPENAI_API = "https://api.openai.com/v1"


async def upload_training_file(
    jsonl_content: str,
    *,
    api_key: str,
) -> str:
    """Upload JSONL; returns file_id."""
    headers = {"Authorization": f"Bearer {api_key}"}
    files = {
        "file": ("training.jsonl", io.BytesIO(jsonl_content.encode("utf-8")), "application/json"),
    }
    data = {"purpose": "fine-tune"}
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(f"{OPENAI_API}/files", headers=headers, files=files, data=data)
        r.raise_for_status()
        return str(r.json()["id"])


async def create_fine_tuning_job(
    *,
    training_file_id: str,
    model: str,
    api_key: str,
    hyperparameters: dict[str, Any] | None = None,
    suffix: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "training_file": training_file_id,
        "model": model,
    }
    if hyperparameters:
        body["hyperparameters"] = hyperparameters
    if suffix:
        body["suffix"] = suffix[:18]
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(
            f"{OPENAI_API}/fine_tuning/jobs",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=body,
        )
        r.raise_for_status()
        return r.json()


async def retrieve_fine_tuning_job(job_id: str, *, api_key: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(
            f"{OPENAI_API}/fine_tuning/jobs/{job_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        r.raise_for_status()
        return r.json()
