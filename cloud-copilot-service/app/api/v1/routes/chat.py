from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.deps import require_matching_tenant
from app.config.logging import get_logger
from app.config.settings import get_settings
from app.events.kafka_producer import KafkaEventProducer
from app.schemas.chat import ChatRequest, ChatResponse
from app.security.rbac import Permission, require_permissions
from app.services.chat_orchestrator import ChatOrchestrator
from app.utils.context import TenantContext

router = APIRouter(prefix="/chat", tags=["chat"])
logger = get_logger(__name__)


@router.post("/completions", response_model=ChatResponse, response_model_exclude_none=True)
async def chat_completions(
    body: ChatRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> ChatResponse:
    require_matching_tenant(request, body.tenant_id)
    orchestrator = getattr(request.app.state, "chat_orchestrator", None)
    if orchestrator is None:
        logger.warning("chat_orchestrator_missing_creating_lazy")
        kafka = getattr(request.app.state, "kafka_producer", None)
        if kafka is None:
            kafka = KafkaEventProducer(get_settings())
        orchestrator = ChatOrchestrator(settings=get_settings(), kafka=kafka)
        request.app.state.chat_orchestrator = orchestrator
    try:
        return await orchestrator.handle(body)
    except Exception as exc:
        logger.exception("chat_completions_failed", tenant_id=str(body.tenant_id))
        detail = str(exc).strip() or exc.__class__.__name__
        if "Qdrant" in detail or "AlreadyLocked" in detail:
            detail = (
                f"{detail}. Feche outras instancias do FastAPI que usam QDRANT_PATH "
                "ou use apenas um processo uvicorn."
            )
        raise HTTPException(status_code=503, detail=f"Chat falhou: {detail}") from exc


@router.post("/completions/stream")
async def chat_completions_stream(
    body: ChatRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
):
    require_matching_tenant(request, body.tenant_id)
    settings = get_settings()
    if not settings.chat_streaming_enabled:
        raise HTTPException(status_code=501, detail="Streaming desabilitado (CHAT_STREAMING_ENABLED=false)")
    orchestrator = getattr(request.app.state, "chat_orchestrator", None)
    if orchestrator is None:
        kafka = getattr(request.app.state, "kafka_producer", None) or KafkaEventProducer(settings)
        orchestrator = ChatOrchestrator(settings=settings, kafka=kafka)
        request.app.state.chat_orchestrator = orchestrator

    async def event_generator():
        async for event in orchestrator.handle_stream(body):
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
