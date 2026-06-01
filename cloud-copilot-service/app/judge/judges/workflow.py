"""Workflow Judge — loops, retries, efficiency."""

from __future__ import annotations

from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import WorkflowVerdict


class WorkflowJudge:
    name = "workflow"

    def evaluate(self, ctx: JudgeEvaluationContext) -> WorkflowVerdict:
        issues: list[str] = []
        loop_detected = False
        retry_storm = ctx.retry_count >= 3
        recursive = False

        steps = ctx.workflow_steps or []
        if len(steps) > 25:
            issues.append("excessive_steps")
            loop_detected = True

        agents = [s.get("agent") for s in steps if isinstance(s, dict)]
        if len(agents) != len(set(a for a in agents if a)):
            if len(agents) > 8:
                loop_detected = True
                issues.append("repeated_agent_sequence")

        if "recursive" in (ctx.user_prompt + ctx.llm_response).lower():
            recursive = True
            issues.append("recursive_keyword")

        if retry_storm:
            issues.append("retry_storm")

        wf_meta = ctx.metadata.get("workflow") or {}
        if wf_meta.get("loop_detected"):
            loop_detected = True
            issues.append("runtime_loop_flag")

        efficiency = 0.9
        if loop_detected:
            efficiency -= 0.4
        if retry_storm:
            efficiency -= 0.25
        if recursive:
            efficiency -= 0.2
        efficiency = max(0.0, min(1.0, efficiency))

        return WorkflowVerdict(
            workflow_valid=not loop_detected and not retry_storm,
            loop_detected=loop_detected,
            retry_storm=retry_storm,
            recursive_agents=recursive,
            efficiency_score=round(efficiency, 3),
            issues=issues,
        )
