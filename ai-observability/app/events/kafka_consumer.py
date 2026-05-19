"""Consume AI telemetry events from Kafka."""

from __future__ import annotations

import asyncio
import json

from app.config.settings import Settings, get_settings
from app.logging.structured import get_logger
from app.models.schemas import TelemetryIngestRequest
from app.services.ingestion import TelemetryIngestionService
from app.telemetry.context import TelemetryContext, set_context
from app.telemetry.envelope import TelemetryEventType
from app.metrics.registry import metrics

logger = get_logger(__name__)


class KafkaTelemetryConsumer:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._svc = TelemetryIngestionService()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if not self._settings.kafka_enabled:
            logger.info("kafka_consumer_disabled")
            return
        try:
            from aiokafka import AIOKafkaConsumer
        except ImportError:
            logger.warning("aiokafka_not_installed")
            return

        consumer = AIOKafkaConsumer(
            self._settings.kafka_telemetry_topic,
            bootstrap_servers=self._settings.kafka_bootstrap_servers,
            group_id=self._settings.kafka_consumer_group,
            enable_auto_commit=True,
            auto_offset_reset="latest",
        )
        await consumer.start()
        logger.info("kafka_consumer_started", topic=self._settings.kafka_telemetry_topic)

        async def _loop() -> None:
            try:
                async for msg in consumer:
                    await self._handle(msg.value)
            except asyncio.CancelledError:
                pass
            finally:
                await consumer.stop()

        self._task = asyncio.create_task(_loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _handle(self, raw: bytes) -> None:
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return
        tenant_id = data.get("tenant_id")
        trace_id = data.get("trace_id")
        if not tenant_id or not trace_id:
            return
        set_context(
            TelemetryContext(
                tenant_id=str(tenant_id),
                trace_id=str(trace_id),
                user_id=data.get("user_id"),
                workflow_id=data.get("workflow_id"),
                session_id=data.get("session_id"),
            )
        )
        event_type = data.get("event_type") or data.get("type")
        try:
            et = TelemetryEventType(event_type)
        except ValueError:
            return
        metrics.kafka_events.labels(topic=self._settings.kafka_telemetry_topic, event_type=et.value).inc()
        req = TelemetryIngestRequest(
            event_type=et,
            tenant_id=str(tenant_id),
            trace_id=str(trace_id),
            user_id=data.get("user_id"),
            workflow_id=data.get("workflow_id"),
            session_id=data.get("session_id"),
            service=data.get("service", "cloud-copilot"),
            severity=data.get("severity", "info"),
            payload=data.get("payload") or data,
        )
        await self._svc.ingest(req)
