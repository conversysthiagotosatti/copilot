"""Telemetry ingestion orchestration."""

from __future__ import annotations

from app.agents.loop_detector import WorkflowLoopDetector
from app.agents.observer import AgentObserver
from app.alerts.engine import AlertEngine
from app.llm.observer import LlmObserver
from app.logging.structured import get_logger
from app.models.orm import SecurityEventORM, TelemetryEventORM
from app.models.schemas import (
    AgentMetricsIngest,
    LlmMetricsIngest,
    RagMetricsIngest,
    TelemetryIngestRequest,
    ToolMetricsIngest,
    WorkflowMetricsIngest,
)
from app.rag.observer import RagObserver
from app.repositories.postgres import get_session_factory
from app.security.detectors import SecurityDetector
from app.services.hallucination import HallucinationAnalyzer
from app.telemetry.context import assert_tenant_access
from app.telemetry.envelope import TelemetryEnvelope
from app.tools.observer import ToolObserver
from app.workflows.observer import WorkflowObserver
from app.events.loki_client import push_log
from app.metrics.registry import metrics

logger = get_logger(__name__)


class TelemetryIngestionService:
    def __init__(self) -> None:
        self.llm = LlmObserver()
        self.rag = RagObserver()
        self.tools = ToolObserver()
        self.agents = AgentObserver()
        self.workflows = WorkflowObserver()
        self.security = SecurityDetector()
        self.hallucination = HallucinationAnalyzer()
        self.alerts = AlertEngine()
        self.loops = WorkflowLoopDetector()

    async def ingest(self, req: TelemetryIngestRequest) -> dict:
        assert_tenant_access(req.tenant_id)
        env = TelemetryEnvelope(
            event_type=req.event_type,
            tenant_id=req.tenant_id,
            trace_id=req.trace_id,
            user_id=req.user_id,
            workflow_id=req.workflow_id,
            session_id=req.session_id,
            service=req.service,
            severity=req.severity,
            payload=req.payload,
        )
        await self._persist(env)
        self._record_judge_metrics(req)
        self.alerts.evaluate(
            tenant_id=req.tenant_id,
            trace_id=req.trace_id,
            event=req.event_type.value,
            payload=req.payload,
        )
        metrics.kafka_events.labels(topic="ingest", event_type=req.event_type.value).inc()
        return {"accepted": True, "event_type": req.event_type.value}

    def _record_judge_metrics(self, req: TelemetryIngestRequest) -> None:
        et = req.event_type.value
        if et not in ("judge.execution.completed", "judge.execution.blocked"):
            return
        p = req.payload or {}
        outcome = "blocked" if et == "judge.execution.blocked" or p.get("blocked") else "approved"
        if p.get("escalated") and outcome != "blocked":
            outcome = "escalated"
        metrics.judge_executions.labels(tenant_id=req.tenant_id, outcome=outcome).inc()
        lat_ms = p.get("latency_ms")
        if lat_ms is not None:
            try:
                metrics.judge_latency.labels(tenant_id=req.tenant_id).observe(
                    max(float(lat_ms), 1) / 1000.0
                )
            except (TypeError, ValueError):
                pass
        hr = p.get("hallucination_risk")
        if hr is not None:
            try:
                metrics.judge_hallucination_risk.labels(tenant_id=req.tenant_id).observe(
                    float(hr)
                )
            except (TypeError, ValueError):
                pass
        gs = p.get("groundedness_score")
        if gs is not None:
            try:
                metrics.judge_groundedness.labels(tenant_id=req.tenant_id).observe(float(gs))
            except (TypeError, ValueError):
                pass
        if p.get("tenant_violation"):
            metrics.security_events.labels(
                tenant_id=req.tenant_id,
                severity="critical",
                event="judge_tenant_violation",
            ).inc()
        for threat in (p.get("security_threats") or [])[:3]:
            metrics.security_events.labels(
                tenant_id=req.tenant_id,
                severity="high",
                event=str(threat)[:48],
            ).inc()

    async def ingest_llm(self, body: LlmMetricsIngest) -> dict:
        assert_tenant_access(body.tenant_id)
        findings = self.security.analyze_prompt(
            body.reply_preview or "",
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            user_id=body.user_id,
        )
        for f in findings:
            await self._persist_security(finding_to_orm(f, body.tenant_id, body.trace_id))

        h_score = self.hallucination.analyze(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            reply=body.reply_preview or "",
            rag_chunks_used=body.rag_chunks_used,
            avg_similarity=body.avg_similarity,
            gated_reason=body.gated_reason,
            citations=body.citations,
        )
        hallucination = body.hallucination or h_score.detected

        llm_phase_ms = body.llm_latency_ms if body.llm_latency_ms is not None else body.latency_ms
        env = self.llm.record_completion(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            model=body.model,
            latency_ms=llm_phase_ms,
            input_tokens=body.input_tokens,
            output_tokens=body.output_tokens,
            outcome=body.outcome,
            hallucination=hallucination,
            workflow_id=body.workflow_id,
            session_id=body.session_id,
        )
        env.payload["end_to_end_latency_ms"] = body.latency_ms
        if body.rag_latency_ms is not None:
            env.payload["rag_latency_ms"] = body.rag_latency_ms
        await self._persist(env)
        if body.rag_latency_ms is not None and body.rag_latency_ms > 0:
            rag_env = self.rag.record_retrieval(
                tenant_id=body.tenant_id,
                trace_id=f"{body.trace_id}-rag",
                collection="chat",
                latency_ms=body.rag_latency_ms,
                similarity_scores=[],
                empty=False,
                workflow_id=body.workflow_id,
                session_id=body.session_id,
            )
            await self._persist(rag_env)
        h_env = self.hallucination.to_envelope(
            h_score,
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            model=body.model,
            workflow_id=body.workflow_id,
        )
        if h_env:
            await self._persist(h_env)

        if body.workflow_id:
            self.loops.record_step(body.tenant_id, body.workflow_id)

        return {"accepted": True, "hallucination_score": h_score.score}

    async def ingest_rag(self, body: RagMetricsIngest) -> dict:
        assert_tenant_access(body.tenant_id)
        env = self.rag.record_retrieval(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            collection=body.collection,
            latency_ms=body.latency_ms,
            similarity_scores=body.similarity_scores,
            empty=len(body.similarity_scores) == 0,
            workflow_id=body.workflow_id,
            session_id=body.session_id,
        )
        await self._persist(env)
        return {"accepted": True}

    async def ingest_tool(self, body: ToolMetricsIngest) -> dict:
        assert_tenant_access(body.tenant_id)
        env = self.tools.record_execution(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            tool=body.tool,
            latency_ms=body.latency_ms,
            success=body.success,
            workflow_id=body.workflow_id,
            error=body.error,
        )
        await self._persist(env)
        return {"accepted": True}

    async def ingest_agent(self, body: AgentMetricsIngest) -> dict:
        assert_tenant_access(body.tenant_id)
        env = self.agents.record_execution(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            agent=body.agent,
            action=body.action,
            latency_ms=body.latency_ms,
            success=body.success,
            service=body.service,
            workflow_id=body.workflow_id,
            session_id=body.session_id,
            user_id=body.user_id,
            outcome=body.outcome,
            amount=body.amount,
            cliente_id=body.cliente_id,
            reply_preview=body.reply_preview,
            error=body.error,
            metadata=body.metadata,
        )
        await self._persist(env)
        return {"accepted": True, "agent": body.agent, "action": body.action}

    async def ingest_workflow(self, body: WorkflowMetricsIngest) -> dict:
        assert_tenant_access(body.tenant_id)
        if body.retries:
            loop = self.loops.record_retry(body.tenant_id, body.workflow_id)
            if loop.loop_detected:
                logger.warning("workflow_loop", reason=loop.reason, steps=loop.step_count)
        env = self.workflows.record_workflow(
            tenant_id=body.tenant_id,
            trace_id=body.trace_id,
            workflow_id=body.workflow_id,
            duration_ms=body.duration_ms,
            success=body.success,
            failed_steps=body.failed_steps,
            retries=body.retries,
        )
        await self._persist(env)
        if body.success:
            self.loops.reset_workflow(body.tenant_id, body.workflow_id)
        return {"accepted": True}

    async def _persist(self, env: TelemetryEnvelope) -> None:
        logger.info("telemetry_event", **env.log_fields())
        await push_log(env.log_fields())
        try:
            factory = get_session_factory()
            async with factory() as db:
                db.add(
                    TelemetryEventORM(
                        tenant_id=env.tenant_id,
                        trace_id=env.trace_id,
                        user_id=env.user_id,
                        workflow_id=env.workflow_id,
                        session_id=env.session_id,
                        event_type=env.event_type.value,
                        severity=env.severity,
                        service=env.service,
                        payload=env.payload,
                    )
                )
                await db.commit()
        except Exception as exc:
            logger.warning("telemetry_db_persist_failed", error=str(exc))

    async def _persist_security(self, row: SecurityEventORM) -> None:
        try:
            factory = get_session_factory()
            async with factory() as db:
                db.add(row)
                await db.commit()
        except Exception as exc:
            logger.warning("security_db_persist_failed", error=str(exc))


def finding_to_orm(finding, tenant_id: str, trace_id: str) -> SecurityEventORM:
    from app.security.detectors import SecurityFinding

    f: SecurityFinding = finding
    return SecurityEventORM(
        tenant_id=tenant_id,
        trace_id=trace_id,
        severity=f.severity,
        event=f.event,
        detail=f.detail,
        metadata_=f.metadata,
    )
