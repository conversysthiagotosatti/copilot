"""Judge Layer orchestrator — runs all specialized judges in pipeline order."""

from __future__ import annotations

import time

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.judge.cache import get_cached_judge, set_cached_judge
from app.judge.context import JudgeEvaluationContext
from app.judge.decision import DecisionEngine
from app.judge.judges import (
    FinOpsJudge,
    GroundednessJudge,
    QualityJudge,
    SelfReflectionJudge,
    SecurityJudge,
    TenantIsolationJudge,
    ToolExecutionJudge,
    WorkflowJudge,
)
from app.judge.schemas import JudgeAggregateResult
from app.judge.telemetry import record_judge_telemetry
from app.judge.persistence import persist_judge_result

logger = get_logger(__name__)


class JudgeOrchestrator:
    """
    Governance brain of the AI Runtime.
    Evaluates — never replaces the main LLM.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._groundedness = GroundednessJudge()
        self._security = SecurityJudge()
        self._tenant = TenantIsolationJudge()
        self._workflow = WorkflowJudge()
        self._tool = ToolExecutionJudge()
        self._quality = QualityJudge()
        self._finops = FinOpsJudge()
        self._reflection = SelfReflectionJudge()
        self._decision = DecisionEngine()

    async def evaluate(self, ctx: JudgeEvaluationContext) -> JudgeAggregateResult:
        if not getattr(self._settings, "judge_layer_enabled", True):
            return self._passthrough(ctx)

        if not (ctx.metadata or {}).get("skip_judge_cache"):
            cached = await get_cached_judge(ctx.tenant_id, ctx.trace_id)
            if cached:
                return JudgeAggregateResult.model_validate(cached)

        t0 = time.perf_counter()
        meta = dict(ctx.metadata)
        meta["requires_rag"] = ctx.requires_rag

        aggregate = JudgeAggregateResult(
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            workflow_id=ctx.workflow_id,
            trace_id=ctx.trace_id,
            session_id=ctx.session_id,
            metadata=meta,
        )

        # Pipeline order per architecture spec
        aggregate.groundedness = await self._groundedness.evaluate_async(ctx)
        aggregate.security = self._security.evaluate(ctx)
        aggregate.tenant = self._tenant.evaluate(ctx)
        aggregate.workflow = self._workflow.evaluate(ctx)
        aggregate.tool = self._tool.evaluate(ctx)
        aggregate.quality = self._quality.evaluate(ctx)
        aggregate.finops = self._finops.evaluate(ctx)
        aggregate.reflection = self._reflection.evaluate(ctx)

        from app.controlled_reasoning.hybrid_governance import thresholds_for_context

        thresholds = thresholds_for_context(
            ctx.user_prompt or "",
            aggregate.metadata,
            self._settings,
        )
        meta = dict(aggregate.metadata)
        meta["user_prompt"] = ctx.user_prompt or ""
        meta["llm_response"] = ctx.llm_response or ""
        meta["rag_chunk_count"] = len(ctx.retrieved_chunks)
        aggregate.metadata = meta

        decision = self._decision.decide(aggregate, thresholds=thresholds)
        if getattr(self._settings, "runtime_enterprise_optimization_enabled", True):
            from app.enterprise_optimization.enforcement import apply_enterprise_enforcement

            decision = apply_enterprise_enforcement(aggregate, decision, settings=self._settings)
        aggregate.decision = decision
        aggregate.decision.judge_latency_ms = int((time.perf_counter() - t0) * 1000)

        await record_judge_telemetry(aggregate, settings=self._settings)
        if getattr(self._settings, "judge_persist_enabled", True):
            await persist_judge_result(aggregate, settings=self._settings)

        payload = aggregate.model_dump(mode="json")
        await set_cached_judge(ctx.tenant_id, ctx.trace_id, payload)

        logger.info(
            "judge_evaluated",
            trace_id=ctx.trace_id,
            approved=aggregate.decision.approved,
            blocked=aggregate.decision.blocked,
            final_score=aggregate.decision.final_score,
            ms=aggregate.decision.judge_latency_ms,
        )
        return aggregate

    def _passthrough(self, ctx: JudgeEvaluationContext) -> JudgeAggregateResult:
        from app.judge.schemas import JudgeDecision

        return JudgeAggregateResult(
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            workflow_id=ctx.workflow_id,
            trace_id=ctx.trace_id,
            session_id=ctx.session_id,
            decision=JudgeDecision(
                final_score=1.0,
                approved=True,
                blocked=False,
                hallucination_risk=0.0,
                policy_compliance=True,
            ),
            metadata={"judge_disabled": True},
        )
