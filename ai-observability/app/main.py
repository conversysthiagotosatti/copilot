"""AI Runtime Observability — FastAPI application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import api_v1_router
from app.dashboard.routes import router as dashboard_router
from app.config.settings import get_settings
from app.events.kafka_consumer import KafkaTelemetryConsumer
from app.logging.structured import configure_logging, get_logger
from app.middleware.metrics_middleware import MetricsMiddleware
from app.middleware.tenant_middleware import TenantMiddleware
from app.middleware.trace_middleware import TraceMiddleware
from app.repositories.postgres import dispose_engine

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(json_logs=settings.environment == "production")
    consumer = KafkaTelemetryConsumer(settings)
    try:
        await consumer.start()
    except Exception as exc:
        logger.warning("kafka_start_skipped", error=str(exc))
    app.state.kafka_consumer = consumer
    logger.info("ai_observability_started", port=settings.port)
    yield
    await consumer.stop()
    await dispose_engine()
    logger.info("ai_observability_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Conversys AI Runtime Observability",
        version=__version__,
        description="Enterprise AI Ops: RAG, LLM, agents, tools, security, FinOps, multi-tenant.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(TraceMiddleware)
    app.add_middleware(TenantMiddleware)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router)
    return app


app = create_app()
