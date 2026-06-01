"""Celery / asyncio background execution for long-running workflows."""

from __future__ import annotations

import asyncio
import uuid

from app.config.logging import get_logger
from app.config.settings import get_settings
from app.runtime.schemas import RuntimeExecuteRequest

logger = get_logger(__name__)


def enqueue_runtime_workflow(req: RuntimeExecuteRequest) -> str:
    """Enqueue workflow — Celery when enabled, else asyncio background task."""
    settings = get_settings()
    job_id = req.workflow_id or f"job-{uuid.uuid4().hex[:12]}"

    if settings.celery_enabled:
        try:
            from app.runtime.celery_app import run_workflow_task

            run_workflow_task.delay(req.model_dump(mode="json"))
            return job_id
        except Exception as exc:
            logger.warning("celery_enqueue_failed", error=str(exc))

    asyncio.create_task(_run_async(req))
    return job_id


async def _run_async(req: RuntimeExecuteRequest) -> None:
    from app.runtime.executor import AgentRuntimeExecutor

    try:
        await AgentRuntimeExecutor().execute(req)
    except Exception:
        logger.exception("background_runtime_failed", workflow_id=req.workflow_id)
