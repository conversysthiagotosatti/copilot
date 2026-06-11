"""API v1 route aggregation."""

from fastapi import APIRouter

from app.api.v1.routes import (
    analysis,
    cesta,
    chat,
    credits,
    cost,
    finetuning,
    health,
    intent,
    judge,
    llm_config,
    machines,
    provisioning,
    rag,
    runtime,
    tenant_config,
    terraform,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(chat.router)
api_v1_router.include_router(credits.router)
api_v1_router.include_router(machines.router)
api_v1_router.include_router(cesta.router)
api_v1_router.include_router(intent.router)
api_v1_router.include_router(judge.router)
api_v1_router.include_router(finetuning.router)
api_v1_router.include_router(terraform.router)
api_v1_router.include_router(provisioning.router)
api_v1_router.include_router(analysis.router)
api_v1_router.include_router(runtime.router)
api_v1_router.include_router(cost.router)
api_v1_router.include_router(rag.router)
api_v1_router.include_router(tenant_config.router)
api_v1_router.include_router(llm_config.router)
