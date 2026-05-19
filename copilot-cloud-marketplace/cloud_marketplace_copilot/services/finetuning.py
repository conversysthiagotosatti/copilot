"""Fine-tuning: exemplos, export JSONL e modelo ativo por cliente."""

from __future__ import annotations

import json
from typing import Any

from django.db.models import Q
from django.utils import timezone

from cloud_marketplace_copilot.models import (
    CopilotFineTuneExample,
    CopilotFineTuneJob,
    CopilotTenantConfig,
)


def list_training_examples(
    cliente_id: int,
    *,
    approved_only: bool = True,
    min_rating: int = 4,
    limit: int = 5000,
) -> list[dict[str, Any]]:
    qs = CopilotFineTuneExample.objects.filter(cliente_id=cliente_id)
    if approved_only:
        qs = qs.filter(approved=True)
    else:
        qs = qs.filter(Q(approved=True) | Q(rating__gte=min_rating))
    rows = qs.order_by("-created_at")[:limit]
    return [
        {
            "id": row.id,
            "user_prompt": row.user_prompt,
            "ideal_assistant": row.ideal_assistant,
            "system_prompt": row.system_prompt or "",
            "rating": row.rating,
            "approved": row.approved,
            "source": row.source,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def examples_to_jsonl_lines(examples: list[dict[str, Any]], *, default_system: str = "") -> list[str]:
    lines: list[str] = []
    for ex in examples:
        system = (ex.get("system_prompt") or default_system or "").strip()
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": ex["user_prompt"]})
        messages.append({"role": "assistant", "content": ex["ideal_assistant"]})
        lines.append(json.dumps({"messages": messages}, ensure_ascii=False))
    return lines


def create_feedback_example(
    *,
    cliente_id: int,
    user_prompt: str,
    ideal_assistant: str,
    system_prompt: str = "",
    rating: int | None = None,
    approved: bool = False,
    session_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> CopilotFineTuneExample:
    auto_approve = approved or (rating is not None and rating >= 4)
    return CopilotFineTuneExample.objects.create(
        cliente_id=cliente_id,
        user_prompt=user_prompt.strip(),
        ideal_assistant=ideal_assistant.strip(),
        system_prompt=system_prompt.strip(),
        rating=rating,
        approved=auto_approve,
        session_id=session_id,
        source=CopilotFineTuneExample.Source.FEEDBACK,
        metadata=metadata or {},
    )


def get_active_fine_tuned_model(cliente_id: int) -> str | None:
    cfg = CopilotTenantConfig.objects.filter(cliente_id=cliente_id, enabled=True).first()
    if not cfg:
        return None
    model = (cfg.fine_tuned_model or "").strip()
    return model or None


def set_active_fine_tuned_model(cliente_id: int, model_id: str) -> CopilotTenantConfig:
    cfg, _ = CopilotTenantConfig.objects.get_or_create(
        cliente_id=cliente_id,
        defaults={"enabled": True},
    )
    cfg.fine_tuned_model = (model_id or "").strip()
    cfg.save(update_fields=["fine_tuned_model", "updated_at"])
    return cfg


def create_job_record(
    *,
    cliente_id: int,
    base_model: str,
    examples_count: int,
    hyperparameters: dict[str, Any] | None = None,
) -> CopilotFineTuneJob:
    return CopilotFineTuneJob.objects.create(
        cliente_id=cliente_id,
        base_model=base_model,
        examples_count=examples_count,
        hyperparameters=hyperparameters or {},
        status=CopilotFineTuneJob.Status.PENDING,
    )


def update_job_from_openai(
    job: CopilotFineTuneJob,
    *,
    openai_job_id: str | None = None,
    training_file_id: str | None = None,
    status: str | None = None,
    fine_tuned_model: str | None = None,
    error_message: str | None = None,
) -> CopilotFineTuneJob:
    if openai_job_id is not None:
        job.openai_job_id = openai_job_id
    if training_file_id is not None:
        job.training_file_id = training_file_id
    if status is not None:
        job.status = status
    if fine_tuned_model is not None:
        job.fine_tuned_model = fine_tuned_model
    if error_message is not None:
        job.error_message = error_message
    if status == CopilotFineTuneJob.Status.SUCCEEDED:
        job.completed_at = timezone.now()
        if job.fine_tuned_model:
            set_active_fine_tuned_model(job.cliente_id, job.fine_tuned_model)
    job.save()
    return job
