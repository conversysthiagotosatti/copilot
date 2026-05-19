"""FastAPI application factory."""

from contextlib import asynccontextmanager

from pathlib import Path

import time
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from jose import jwt
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1.router import api_v1_router
from app.config.logging import configure_logging, get_logger
from app.config.settings import get_settings
from app.events.kafka_producer import KafkaEventProducer
from app.middleware.performance import PerformanceMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security import SecurityMiddleware
from app.middleware.tenant import TenantMiddleware
from app.rag.qdrant_client import (
    build_qdrant_client,
    close_qdrant_clients,
    effective_qdrant_mode,
    resolve_qdrant_path,
)
from app.repositories.postgres import dispose_engine
from app.services.chat_orchestrator import ChatOrchestrator
from app.telemetry.metrics import metrics_registry
from app.telemetry.otel import instrument_fastapi, setup_tracing

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(
        json_logs=settings.environment == "production",
        log_level="DEBUG" if settings.debug else "INFO",
    )
    setup_tracing(settings)

    producer = KafkaEventProducer(settings)
    if settings.kafka_enabled and (settings.kafka_bootstrap_servers or "").strip():
        try:
            await producer.start()
        except Exception as exc:
            logger.warning("kafka_start_skipped", error=str(exc))
    else:
        logger.info("kafka_disabled", enabled=settings.kafka_enabled)

    q_mode = effective_qdrant_mode(settings)
    try:
        build_qdrant_client(settings)
        if q_mode == "local":
            logger.info("qdrant_ready", mode=q_mode, path=str(resolve_qdrant_path(settings)))
        else:
            logger.info("qdrant_ready", mode=q_mode, url=settings.qdrant_url)
    except Exception as exc:
        logger.error(
            "qdrant_unavailable",
            mode=q_mode,
            error=str(exc),
            hint=(
                "Modo server: docker compose -f infra/docker/docker-compose.yml up qdrant -d. "
                "Modo local: um unico uvicorn, sem --reload."
            ),
        )

    app.state.settings = settings
    app.state.kafka_producer = producer
    app.state.chat_orchestrator = ChatOrchestrator(
        settings=settings,
        kafka=producer,
    )

    if settings.rag_cache_warm_on_startup and settings.rag_retrieval_cache_enabled:
        try:
            from app.cache.retrieval.warming import warm_retrieval_cache
            from uuid import UUID as _UUID

            default_tenant = _UUID("550e8400-e29b-41d4-a716-446655440000")
            await warm_retrieval_cache(default_tenant, settings=settings)
        except Exception as exc:
            logger.warning("retrieval_cache_warm_startup_skipped", error=str(exc))

    logger.info("service_started", env=settings.environment)

    yield

    try:
        await producer.stop()
    except Exception:
        logger.warning("kafka_stop_failed")
    close_qdrant_clients()
    await dispose_engine()
    logger.info("service_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
    )

    cors_origins = list(settings.cors_origins)
    if settings.environment in ("local", "dev") and not cors_origins:
        cors_origins = [
            "http://127.0.0.1:8020",
            "http://localhost:8020",
            "http://127.0.0.1:8010",
            "http://localhost:8010",
        ]
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.add_middleware(TenantMiddleware, settings=settings)
    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(PerformanceMiddleware)

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    static_dir = Path(__file__).resolve().parent / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/playground", include_in_schema=False)
    @app.get("/playground/", include_in_schema=False)
    async def copilot_playground():
        page = static_dir / "copilot_playground.html"
        if not page.is_file():
            return Response(content="Playground nao encontrado.", status_code=404)
        try:
            return HTMLResponse(content=page.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.exception("playground_read_failed", path=str(page))
            return Response(
                content=f"Erro ao carregar playground: {exc}",
                status_code=500,
                media_type="text/plain; charset=utf-8",
            )

    @app.get("/playground/mint-jwt", include_in_schema=False)
    async def playground_mint_jwt(
        tenant_id: str = Query(...),
        user_id: str = Query(default="playground-user"),
    ):
        """Emite JWT HS256 para o playground (somente ambiente local/dev)."""
        if settings.environment not in ("local", "dev"):
            return JSONResponse(
                status_code=403,
                content={"detail": "mint-jwt disponivel apenas em local/dev."},
            )
        if not settings.jwt_hs256_secret:
            return JSONResponse(status_code=503, content={"detail": "JWT_HS256_SECRET nao configurado."})
        try:
            tid = str(UUID(tenant_id.strip()))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="tenant_id invalido.") from exc
        payload = {
            "tenant_id": tid,
            "user_id": (user_id or "playground-user").strip(),
            "roles": ["admin"],
            "permissions": ["rag:read", "rag:write", "chat:write", "chat:read", "tenant:admin"],
            "exp": int(time.time()) + 3600,
        }
        token = jwt.encode(
            payload,
            settings.jwt_hs256_secret.get_secret_value(),
            algorithm="HS256",
        )
        if isinstance(token, bytes):
            token = token.decode("ascii")
        return {"access_token": token, "token_type": "bearer", "tenant_id": tid}

    @app.get("/health", include_in_schema=False)
    async def root_health():
        from app.schemas.common import HealthResponse

        return HealthResponse(status="ok", service=settings.app_name, version=__version__)

    @app.get("/ready", include_in_schema=False)
    async def readiness():
        return {"ready": True}

    @app.get("/live", include_in_schema=False)
    async def liveness():
        return {"live": True}

    async def _prometheus_metrics() -> Response:
        body, ctype = metrics_registry.render_prometheus()
        return Response(content=body, media_type=ctype)

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return await _prometheus_metrics()

    @app.get(f"{settings.api_v1_prefix}/metrics", include_in_schema=False)
    async def metrics_v1() -> Response:
        return await _prometheus_metrics()

    instrument_fastapi(app, settings=settings)
    return app


app = create_app()
