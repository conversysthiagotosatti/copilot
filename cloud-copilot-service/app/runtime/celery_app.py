"""Celery application for distributed agent runtime (optional)."""

from __future__ import annotations

from celery import Celery

from app.config.settings import get_settings

settings = get_settings()

celery_app = Celery(
    "cloud_copilot_runtime",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.task_routes = {"app.runtime.celery_app.run_workflow_task": {"queue": "agent_runtime"}}


@celery_app.task(name="agent_runtime.run_workflow", bind=True, max_retries=3)
def run_workflow_task(self, payload: dict) -> dict:
    import asyncio

    from app.runtime.executor import AgentRuntimeExecutor
    from app.runtime.schemas import RuntimeExecuteRequest

    req = RuntimeExecuteRequest.model_validate(payload)
    result = asyncio.run(AgentRuntimeExecutor().execute(req))
    return result.model_dump()
