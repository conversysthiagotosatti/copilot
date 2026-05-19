"""Async Kafka producer with graceful shutdown."""

import json
from typing import Any
from uuid import UUID, uuid4

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.events.schemas import CopilotEventEnvelope, CopilotEventType

logger = get_logger(__name__)


class KafkaEventProducer:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._producer: AIOKafkaProducer | None = None

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    async def start(self) -> None:
        if self._producer:
            return
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.kafka_bootstrap_servers,
            client_id=self.settings.kafka_client_id,
            security_protocol=self.settings.kafka_security_protocol,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
        )
        await self._producer.start()

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()
            self._producer = None

    async def publish(
        self,
        event_type: CopilotEventType,
        tenant_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        if not self._producer:
            logger.debug("kafka_producer_not_started", event_type=event_type)
            return
        env = CopilotEventEnvelope(
            event_id=str(uuid4()),
            event_type=event_type,
            tenant_id=tenant_id,
            payload=payload,
        )
        try:
            future = self._producer.send(
                self.settings.kafka_copilot_events_topic,
                env.model_dump(mode="json"),
            )
            await future
        except KafkaError as exc:
            logger.error("kafka_publish_failed", error=str(exc), event_type=event_type)
