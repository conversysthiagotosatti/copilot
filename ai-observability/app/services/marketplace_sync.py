"""Sync Copilot traces/messages from Django marketplace tables into telemetry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from app.config.settings import Settings, get_settings
from app.logging.structured import get_logger
from app.models.orm import TelemetryEventORM
from app.models.schemas import LlmMetricsIngest
from app.repositories.postgres import get_session_factory
from app.services.ingestion import TelemetryIngestionService
from app.telemetry.context import assert_tenant_access

logger = get_logger(__name__)


def _tenant_from_cliente(cliente_id: int | None) -> str:
    if cliente_id is None:
        return "default"
    return str(cliente_id)


class MarketplaceSyncService:
    def __init__(
        self,
        settings: Settings | None = None,
        ingestion: TelemetryIngestionService | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._ingestion = ingestion or TelemetryIngestionService()

    async def list_tenants(self) -> list[str]:
        factory = get_session_factory()
        try:
            async with factory() as db:
                rows = (
                    await db.execute(
                        text(
                            """
                            SELECT DISTINCT COALESCE(cliente_id::text, 'default') AS tenant_id
                            FROM cloud_marketplace_copilot_copilottrace
                            ORDER BY 1
                            """
                        )
                    )
                ).fetchall()
        except Exception as exc:
            logger.warning("marketplace_tenant_list_skipped", error=str(exc))
            default = self._settings.default_tenant_id or "1"
            return [default]
        tenants = [str(r[0]) for r in rows if r[0]]
        if not tenants:
            return [self._settings.default_tenant_id or "1", "default"]
        return tenants

    async def sync_tenant(self, tenant_id: str, hours: int | None = None) -> int:
        """Import marketplace traces not yet present in telemetry_events. Returns rows synced."""
        assert_tenant_access(tenant_id)
        if not self._settings.marketplace_sync_enabled:
            return 0

        window_h = hours if hours is not None else self._settings.marketplace_sync_hours
        since = datetime.now(timezone.utc) - timedelta(hours=window_h)
        cliente_filter: int | None = None
        if tenant_id.isdigit():
            cliente_filter = int(tenant_id)
        elif tenant_id != "default":
            return 0

        factory = get_session_factory()
        synced = 0
        try:
            async with factory() as db:
                if cliente_filter is not None:
                    sql = text(
                        """
                        SELECT id, cliente_id, endpoint, status_code, latency_ms,
                               request_meta, response_meta, created_at
                        FROM cloud_marketplace_copilot_copilottrace
                        WHERE created_at >= :since
                          AND cliente_id = :cliente_id
                        ORDER BY created_at ASC
                        """
                    )
                    params = {"since": since, "cliente_id": cliente_filter}
                else:
                    sql = text(
                        """
                        SELECT id, cliente_id, endpoint, status_code, latency_ms,
                               request_meta, response_meta, created_at
                        FROM cloud_marketplace_copilot_copilottrace
                        WHERE created_at >= :since AND cliente_id IS NULL
                        ORDER BY created_at ASC
                        """
                    )
                    params = {"since": since}

                traces = (await db.execute(sql, params)).fetchall()
        except Exception as exc:
            logger.warning("marketplace_sync_skipped", tenant_id=tenant_id, error=str(exc))
            return 0

        for row in traces:
            trace_pk, cliente_id, endpoint, status_code, latency_ms, request_meta, response_meta, _created = row
            tid = _tenant_from_cliente(cliente_id)
            if tid != tenant_id and tenant_id != "default":
                continue

            trace_id = f"marketplace-trace-{trace_pk}"
            if await self._already_synced(trace_id):
                continue

            req_meta = request_meta if isinstance(request_meta, dict) else {}
            res_meta = response_meta if isinstance(response_meta, dict) else {}
            usage = res_meta.get("usage") if isinstance(res_meta.get("usage"), dict) else {}

            input_tokens = int(usage.get("prompt_tokens") or 0)
            output_tokens = int(usage.get("completion_tokens") or 0)
            model = str(res_meta.get("model") or "unknown")
            session_id = str(req_meta.get("external_session_id") or req_meta.get("session_id") or "")
            outcome = "success" if int(status_code or 200) < 400 else "error"
            if res_meta.get("gated_reason"):
                outcome = "blocked"

            body = LlmMetricsIngest(
                tenant_id=tid,
                trace_id=trace_id,
                model=model,
                latency_ms=float(latency_ms or 0),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                outcome=outcome,
                session_id=session_id or None,
                reply_preview=str(res_meta.get("reply_preview") or "")[:500] or None,
                rag_chunks_used=len(res_meta.get("citations") or []) if isinstance(res_meta.get("citations"), list) else 0,
                gated_reason=res_meta.get("gated_reason"),
                citations=res_meta.get("citations") if isinstance(res_meta.get("citations"), list) else [],
            )
            try:
                await self._ingestion.ingest_llm(body)
                synced += 1
            except Exception as exc:
                logger.warning("marketplace_sync_trace_failed", trace_id=trace_id, error=str(exc))

            if req_meta.get("use_rag"):
                from app.models.schemas import RagMetricsIngest

                rag_body = RagMetricsIngest(
                    tenant_id=tid,
                    trace_id=f"{trace_id}-rag",
                    collection=str(req_meta.get("rag_focus") or "default"),
                    latency_ms=max(1.0, float(latency_ms or 0) * 0.3),
                    similarity_scores=[],
                    session_id=session_id or None,
                )
                try:
                    if not await self._already_synced(rag_body.trace_id):
                        await self._ingestion.ingest_rag(rag_body)
                except Exception as exc:
                    logger.warning("marketplace_sync_rag_failed", trace_id=trace_id, error=str(exc))

        if synced:
            logger.info("marketplace_sync_completed", tenant_id=tenant_id, synced=synced)
        return synced

    async def _already_synced(self, trace_id: str) -> bool:
        factory = get_session_factory()
        async with factory() as db:
            existing = await db.scalar(
                select(TelemetryEventORM.id)
                .where(TelemetryEventORM.trace_id == trace_id)
                .limit(1)
            )
        return existing is not None
