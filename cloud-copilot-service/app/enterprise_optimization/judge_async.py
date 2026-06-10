"""Async deep Judge — fast path blocks/regenerates; deep runs in background."""

from __future__ import annotations

import asyncio
import time
from dataclasses import replace

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.enterprise_optimization.metrics import (
    record_judge_async_latency,
    record_judge_async_scheduled,
)

logger = get_logger(__name__)


def schedule_deep_judge(
    orchestrator,
    ctx,
    *,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()

    async def _deep() -> None:
        t0 = time.perf_counter()
        try:
            deep_ctx = replace(
                ctx,
                trace_id=f"{ctx.trace_id}:deep",
                metadata={**dict(ctx.metadata), "judge_mode": "deep", "skip_judge_cache": True},
            )
            await orchestrator.evaluate(deep_ctx)
            record_judge_async_latency(time.perf_counter() - t0)
        except Exception as exc:
            logger.warning("judge_deep_async_failed", trace_id=ctx.trace_id, error=str(exc))

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_deep())
        record_judge_async_scheduled()
    except RuntimeError:
        logger.debug("judge_deep_no_loop", trace_id=ctx.trace_id)


async def run_judge_with_async_deep(
    orchestrator,
    ctx: "JudgeEvaluationContext",
    reply: str,
    *,
    settings: Settings | None = None,
) -> tuple[str, "JudgeAggregateResult", bool]:
    """
    Returns (reply, aggregate, should_regenerate).
    Deep semantic judge runs after response in background.
    """
    from app.judge.messages import judge_blocked_message
    from app.judge.schemas import JudgeAggregateResult
    from app.runtime_performance.deep_judge_policy import should_run_deep_judge

    s = settings or get_settings()
    pipeline_mode = str((ctx.metadata or {}).get("pipeline_mode") or "deep")

    if pipeline_mode == "fast" and getattr(s, "runtime_performance_enabled", True):
        from app.runtime_performance.judge_v3 import evaluate_fast_v3

        fast: JudgeAggregateResult = await evaluate_fast_v3(ctx, settings=s)
    else:
        from app.enterprise_optimization.judge_fast import evaluate_fast

        fast = await evaluate_fast(ctx, settings=s)

    from app.judge.telemetry import record_judge_telemetry

    await record_judge_telemetry(fast, settings=s)

    if fast.decision.regenerate:
        return reply, fast, True

    if fast.decision.blocked:
        return judge_blocked_message(fast), fast, False

    if should_run_deep_judge(ctx, fast, settings=s):
        schedule_deep_judge(orchestrator, ctx, settings=s)
    return reply, fast, False
