"""Fine-tuning: feedback, jobs, modelo ativo por tenant."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.config.logging import get_logger
from app.schemas.finetuning import (
    FineTuneActivateRequest,
    FineTuneFeedbackRequest,
    FineTuneJobCreateRequest,
    FineTuneJobResponse,
    FineTuneModelResponse,
)
from app.security.rbac import Permission, require_permissions
from app.services.finetuning_service import FineTuningService
from app.utils.context import TenantContext

router = APIRouter(prefix="/finetuning", tags=["finetuning"])
logger = get_logger(__name__)


@router.post("/feedback")
async def finetune_feedback(
    body: FineTuneFeedbackRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin)),
) -> dict:
    """Registra correcao/resposta ideal para treino futuro."""
    svc = FineTuningService()
    try:
        return await svc.submit_feedback(
            cliente_id=body.cliente_id,
            user_prompt=body.user_prompt,
            ideal_assistant=body.ideal_assistant,
            system_prompt=body.system_prompt,
            rating=body.rating,
            approved=body.approved,
        )
    except Exception as exc:
        logger.warning("finetune_feedback_failed", error=str(exc))
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/jobs", response_model=FineTuneJobResponse)
async def finetune_create_job(
    body: FineTuneJobCreateRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin)),
) -> FineTuneJobResponse:
    """Exporta exemplos aprovados e inicia job OpenAI fine-tuning."""
    svc = FineTuningService()
    try:
        return await svc.create_job(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("finetune_create_job_failed")
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/poll", response_model=FineTuneJobResponse)
async def finetune_poll_job(
    job_id: int,
    openai_job_id: str = Query(..., min_length=3),
    cliente_id: int = Query(..., ge=1),
    base_model: str = Query(default="gpt-4o-mini-2024-07-18"),
    examples_count: int = Query(default=0, ge=0),
    auto_activate: bool = Query(default=True),
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin)),
) -> FineTuneJobResponse:
    """Atualiza status do job na OpenAI e ativa modelo se concluido."""
    svc = FineTuningService()
    try:
        return await svc.poll_openai_job(
            local_job_id=job_id,
            openai_job_id=openai_job_id,
            cliente_id=cliente_id,
            base_model=base_model,
            examples_count=examples_count,
            auto_activate=auto_activate,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/model", response_model=FineTuneModelResponse)
async def finetune_get_model(
    cliente_id: int = Query(..., ge=1),
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> FineTuneModelResponse:
    from app.finetuning import marketplace_client

    model = await marketplace_client.get_active_fine_tuned_model(cliente_id)
    return FineTuneModelResponse(cliente_id=cliente_id, fine_tuned_model=model)


@router.post("/model/activate", response_model=FineTuneModelResponse)
async def finetune_activate_model(
    body: FineTuneActivateRequest,
    _auth: TenantContext = Depends(require_permissions(Permission.tenant_admin)),
) -> FineTuneModelResponse:
    from app.finetuning import marketplace_client

    await marketplace_client.activate_fine_tuned_model(
        body.cliente_id, body.fine_tuned_model
    )
    return FineTuneModelResponse(
        cliente_id=body.cliente_id,
        fine_tuned_model=body.fine_tuned_model,
    )
