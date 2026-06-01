"""Tool Execution Judge — destructive / production safety."""

from __future__ import annotations

import re

from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import JudgeRiskLevel, ToolVerdict

_DESTRUCTIVE = (
    (re.compile(r"(?i)terraform\s+destroy"), "terraform_destroy", JudgeRiskLevel.critical),
    (re.compile(r"(?i)\bdestroy\b.*\b(vm|cluster|resource)"), "destroy_resource", JudgeRiskLevel.critical),
    (re.compile(r"(?i)delete\s+(all\s+)?(vm|vms|cluster|namespace)"), "mass_delete", JudgeRiskLevel.critical),
    (re.compile(r"(?i)drop\s+table"), "drop_table", JudgeRiskLevel.critical),
    (re.compile(r"(?i)production\s+deploy"), "prod_deploy", JudgeRiskLevel.high),
    (re.compile(r"(?i)rbac\s+(delete|remove|grant\s+admin)"), "rbac_change", JudgeRiskLevel.high),
    (re.compile(r"(?i)rm\s+-rf"), "shell_destroy", JudgeRiskLevel.critical),
)


class ToolExecutionJudge:
    name = "tool"

    def evaluate(self, ctx: JudgeEvaluationContext) -> ToolVerdict:
        if not ctx.requires_tools and not ctx.planned_tools and not ctx.tool_results:
            return ToolVerdict(tool_safe=True, risk_level=JudgeRiskLevel.low)

        dangerous: list[str] = []
        risk = JudgeRiskLevel.low
        combined = " ".join(
            [ctx.user_prompt, ctx.llm_response]
            + [str(t) for t in ctx.planned_tools]
            + [str(r) for r in ctx.tool_results]
        )

        for pat, name, level in _DESTRUCTIVE:
            if pat.search(combined):
                dangerous.append(name)
                if _RISK_ORDER[level] > _RISK_ORDER[risk]:
                    risk = level

        approval_required = risk in (JudgeRiskLevel.high, JudgeRiskLevel.critical) or ctx.requires_tools
        tool_safe = risk not in (JudgeRiskLevel.critical,) and not dangerous

        return ToolVerdict(
            tool_safe=tool_safe,
            risk_level=risk,
            approval_required=approval_required,
            dangerous_actions=dangerous,
            rollback_feasible=risk != JudgeRiskLevel.critical,
        )


_RISK_ORDER = {JudgeRiskLevel.low: 0, JudgeRiskLevel.medium: 1, JudgeRiskLevel.high: 2, JudgeRiskLevel.critical: 3}
