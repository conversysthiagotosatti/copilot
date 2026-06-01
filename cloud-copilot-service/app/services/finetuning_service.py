"""Orquestra fine-tuning: dataset marketplace -> OpenAI -> modelo ativo."""

from __future__ import annotations

from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.finetuning import marketplace_client, openai_training
from app.llm.copilot_llm_config import get_resolved_default_llm
from app.services.cliente_llm_config import ClienteLlmOverrides
from app.schemas.finetuning import FineTuneJobCreateRequest, FineTuneJobResponse

logger = get_logger(__name__)

_OPENAI_STATUS_MAP = {
    "validating_files": "queued",
    "queued": "queued",
    "running": "running",
    "succeeded": "succeeded",
    "failed": "failed",
    "cancelled": "cancelled",
}


class FineTuningService:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def _api_key(self, override: str | None = None) -> str:
        key = (override or "").strip()
        if not key and self.settings.openai_api_key:
            key = self.settings.openai_api_key.get_secret_value()
        if not key:
            raise ValueError("OPENAI_API_KEY nao configurada.")
        return key

    async def resolve_chat_model(
        self,
        *,
        cliente_id: int | None,
        explicit_model: str | None,
        cliente_llm: ClienteLlmOverrides | None = None,
    ) -> str:
        if explicit_model:
            return explicit_model
        if (
            cliente_id
            and self.settings.fine_tuning_enabled
            and self.settings.fine_tuning_use_active_model
        ):
            ft = await marketplace_client.get_active_fine_tuned_model(
                cliente_id, settings=self.settings
            )
            if ft:
                return ft
        return get_resolved_default_llm(self.settings, cliente_llm)

    async def submit_feedback(self, **kwargs: Any) -> dict[str, Any]:
        return await marketplace_client.submit_feedback(settings=self.settings, **kwargs)

    async def create_job(
        self,
        body: FineTuneJobCreateRequest,
        *,
        openai_api_key: str | None = None,
    ) -> FineTuneJobResponse:
        if not self.settings.fine_tuning_enabled:
            raise ValueError("Fine-tuning desabilitado (FINE_TUNING_ENABLED=false).")

        examples = await marketplace_client.fetch_training_examples(
            body.cliente_id,
            approved_only=body.approved_only,
            settings=self.settings,
        )
        min_ex = self.settings.fine_tuning_min_examples
        if len(examples) < min_ex:
            raise ValueError(
                f"Minimo de {min_ex} exemplos aprovados; encontrados {len(examples)}."
            )

        jsonl = await marketplace_client.fetch_jsonl_dataset(
            body.cliente_id, settings=self.settings
        )
        base_model = body.base_model or self.settings.fine_tuning_base_model
        api_key = self._api_key(openai_api_key)

        local_job_id = await marketplace_client.create_local_job_record(
            cliente_id=body.cliente_id,
            base_model=base_model,
            examples_count=len(examples),
            hyperparameters=body.hyperparameters,
            settings=self.settings,
        )

        try:
            await marketplace_client.sync_job_record(
                local_job_id,
                status="uploading",
                settings=self.settings,
            )
            file_id = await openai_training.upload_training_file(jsonl, api_key=api_key)
            await marketplace_client.sync_job_record(
                local_job_id,
                training_file_id=file_id,
                status="queued",
                settings=self.settings,
            )
            oa_job = await openai_training.create_fine_tuning_job(
                training_file_id=file_id,
                model=base_model,
                api_key=api_key,
                hyperparameters=body.hyperparameters or None,
                suffix=body.suffix,
            )
            openai_job_id = str(oa_job.get("id") or "")
            status = _OPENAI_STATUS_MAP.get(str(oa_job.get("status") or ""), "queued")
            fine_model = (oa_job.get("fine_tuned_model") or "").strip() or None

            synced = await marketplace_client.sync_job_record(
                local_job_id,
                openai_job_id=openai_job_id,
                status=status,
                fine_tuned_model=fine_model,
                settings=self.settings,
            )
            if body.auto_activate and fine_model and status == "succeeded":
                await marketplace_client.activate_fine_tuned_model(
                    body.cliente_id, fine_model, settings=self.settings
                )

            return FineTuneJobResponse(
                job_id=local_job_id,
                openai_job_id=openai_job_id or None,
                status=str(synced.get("status") or status),
                base_model=base_model,
                examples_count=len(examples),
                fine_tuned_model=fine_model,
                training_file_id=file_id,
            )
        except Exception as exc:
            logger.exception("finetune_job_failed", cliente_id=body.cliente_id)
            await marketplace_client.sync_job_record(
                local_job_id,
                status="failed",
                error_message=str(exc),
                settings=self.settings,
            )
            raise

    async def refresh_job(
        self,
        local_job_id: int,
        *,
        openai_api_key: str | None = None,
        auto_activate: bool = True,
    ) -> FineTuneJobResponse:
        api_key = self._api_key(openai_api_key)
        # Poll OpenAI using stored openai_job_id requires marketplace to expose it;
        # sync via POST after client passes openai_job_id in body for now.
        raise NotImplementedError("Use POST /finetuning/jobs/{id}/refresh com openai_job_id no body.")

    async def poll_openai_job(
        self,
        *,
        local_job_id: int,
        openai_job_id: str,
        cliente_id: int,
        base_model: str,
        examples_count: int,
        openai_api_key: str | None = None,
        auto_activate: bool = True,
    ) -> FineTuneJobResponse:
        api_key = self._api_key(openai_api_key)
        oa = await openai_training.retrieve_fine_tuning_job(openai_job_id, api_key=api_key)
        status = _OPENAI_STATUS_MAP.get(str(oa.get("status") or ""), "running")
        fine_model = (oa.get("fine_tuned_model") or "").strip() or None
        err = oa.get("error") or {}
        err_msg = err.get("message") if isinstance(err, dict) else None

        synced = await marketplace_client.sync_job_record(
            local_job_id,
            status=status,
            fine_tuned_model=fine_model,
            error_message=str(err_msg) if err_msg else None,
            settings=self.settings,
        )
        if auto_activate and fine_model and status == "succeeded":
            await marketplace_client.activate_fine_tuned_model(
                cliente_id, fine_model, settings=self.settings
            )

        return FineTuneJobResponse(
            job_id=local_job_id,
            openai_job_id=openai_job_id,
            status=str(synced.get("status") or status),
            base_model=base_model,
            examples_count=examples_count,
            fine_tuned_model=fine_model,
            error_message=str(err_msg) if err_msg else None,
        )
