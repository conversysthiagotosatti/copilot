"""OpenTelemetry SDK initialization for FastAPI."""

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)


def setup_tracing(settings: Settings | None = None) -> trace.Tracer | None:
    s = settings or get_settings()
    if not s.otel_enabled:
        return None

    resource = Resource.create(
        {
            "service.name": s.otel_service_name,
            "deployment.environment": s.environment,
        }
    )
    provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(provider)

    if s.otel_exporter_otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,  # type: ignore[import-not-found]
            )

            exporter = OTLPSpanExporter(endpoint=s.otel_exporter_otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))
        except Exception as exc:
            logger.warning("otel_otlp_exporter_failed", error=str(exc))

    return trace.get_tracer(s.otel_service_name)


def instrument_fastapi(app, settings: Settings | None = None) -> None:
    s = settings or get_settings()
    if not s.otel_enabled:
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)
