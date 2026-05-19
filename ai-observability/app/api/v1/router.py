from fastapi import APIRouter

from app.api.v1.routes import analytics, health, ingest, security, traces

api_v1_router = APIRouter()
api_v1_router.include_router(health.router, tags=["health"])
api_v1_router.include_router(ingest.router, prefix="/telemetry", tags=["telemetry"])
api_v1_router.include_router(security.router, prefix="/security", tags=["security"])
api_v1_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_v1_router.include_router(traces.router, prefix="/traces", tags=["traces"])
