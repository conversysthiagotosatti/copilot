"""Judge Decision Engine — aggregates specialized judges."""

from __future__ import annotations

from app.judge.schemas import (
    JudgeAggregateResult,
    JudgeDecision,
    JudgeRiskLevel,
)
from app.judge.thresholds import JudgeThresholds, load_judge_thresholds, risk_exceeds


class DecisionEngine:
    def decide(
        self,
        result: JudgeAggregateResult,
        thresholds: JudgeThresholds | None = None,
    ) -> JudgeDecision:
        t = thresholds or load_judge_thresholds()
        block_reasons: list[str] = []
        blocked = False
        escalated = False

        g = result.groundedness
        s = result.security
        tn = result.tenant
        tool = result.tool
        wf = result.workflow
        q = result.quality
        f = result.finops

        if g.hallucination_risk > t.hallucination_maximum:
            block_reasons.append(f"hallucination_risk:{g.hallucination_risk:.2f}")
            blocked = True
        if g.groundedness_score < t.groundedness_minimum and result.metadata.get("requires_rag"):
            block_reasons.append(f"groundedness:{g.groundedness_score:.2f}")
            blocked = True

        if t.block_on_prompt_injection and (s.prompt_injection or s.blocked):
            block_reasons.append("prompt_injection")
            blocked = True
        if t.block_on_credential_exposure and s.credential_exposure:
            block_reasons.append("credential_exposure")
            blocked = True
        if risk_exceeds(s.security_risk, t.security_risk_maximum):
            block_reasons.append(f"security_risk:{s.security_risk.value}")
            blocked = True

        if t.block_on_tenant_violation and tn.tenant_violation:
            block_reasons.append("tenant_violation")
            blocked = True

        if t.block_on_unsafe_tool and not tool.tool_safe:
            block_reasons.append("unsafe_tool")
            blocked = True
        if tool.risk_level == JudgeRiskLevel.critical:
            block_reasons.append("tool_critical")
            blocked = True

        if t.block_on_workflow_loop and (wf.loop_detected or wf.retry_storm):
            block_reasons.append("workflow_loop")
            blocked = True

        if f.token_explosion:
            block_reasons.append("token_explosion")
            blocked = True

        weights = {
            "groundedness": 0.25,
            "security": 0.20,
            "tenant": 0.15,
            "tool": 0.10,
            "workflow": 0.10,
            "quality": 0.12,
            "finops": 0.08,
        }
        final_score = (
            g.groundedness_score * weights["groundedness"]
            + (0.0 if s.blocked else (1.0 - _risk_penalty(s.security_risk))) * weights["security"]
            + (1.0 if tn.tenant_safe else 0.0) * weights["tenant"]
            + (1.0 if tool.tool_safe else 0.0) * weights["tool"]
            + wf.efficiency_score * weights["workflow"]
            + q.quality_score * weights["quality"]
            + f.token_efficiency * weights["finops"]
        )
        final_score = round(min(1.0, max(0.0, final_score)), 3)

        if q.quality_score < t.quality_minimum:
            block_reasons.append(f"quality:{q.quality_score:.2f}")
            blocked = True
        if wf.efficiency_score < t.workflow_efficiency_minimum:
            block_reasons.append(f"workflow_efficiency:{wf.efficiency_score:.2f}")
        if f.token_efficiency < t.token_efficiency_minimum and f.token_explosion:
            blocked = True

        if final_score < t.final_score_minimum and not blocked:
            block_reasons.append(f"final_score:{final_score:.2f}")
            blocked = True

        risk_level = _aggregate_risk(s.security_risk, tool.risk_level, blocked=blocked)
        if t.escalate_on_high_risk and risk_level in (JudgeRiskLevel.high, JudgeRiskLevel.critical) and not blocked:
            escalated = tool.approval_required or risk_level == JudgeRiskLevel.high

        approved = not blocked and final_score >= t.final_score_minimum and g.approved

        regenerate = False
        from app.config.settings import get_settings

        s_cfg = get_settings()
        if (
            blocked
            and getattr(s_cfg, "judge_regenerate_on_low_groundedness", True)
            and result.metadata.get("requires_rag")
            and int(result.metadata.get("regeneration_attempt", 0) or 0) < 1
        ):
            grounded_only = block_reasons and not s.blocked and not tn.tenant_violation
            if grounded_only:
                regenerate = True
                blocked = False
                approved = False
                block_reasons.append("regenerate:low_groundedness")

        explainable = list(g.explainable_reasons or g.reasons)
        if approved:
            explainable = explainable or [f"Aprovado — score {final_score:.2f}"]
        elif blocked:
            explainable = explainable or block_reasons

        from app.telemetry.metrics import metrics_registry

        if regenerate:
            metrics_registry.judge_decisions.labels(decision="regenerate").inc()
        elif blocked:
            metrics_registry.judge_decisions.labels(decision="blocked").inc()
        elif approved:
            metrics_registry.judge_decisions.labels(decision="approved").inc()
        else:
            metrics_registry.judge_decisions.labels(decision="review").inc()

        return JudgeDecision(
            final_score=final_score,
            approved=approved,
            blocked=blocked,
            escalated=escalated,
            regenerate=regenerate,
            risk_level=risk_level,
            hallucination_risk=g.hallucination_risk,
            policy_compliance=len(s.policy_violations) == 0 and tn.tenant_safe,
            block_reasons=block_reasons,
            explainable_summary=explainable[:12],
        )


def _risk_penalty(risk: JudgeRiskLevel) -> float:
    return {JudgeRiskLevel.low: 0.0, JudgeRiskLevel.medium: 0.2, JudgeRiskLevel.high: 0.5, JudgeRiskLevel.critical: 0.9}.get(
        risk, 0.3
    )


def _aggregate_risk(*levels: JudgeRiskLevel, blocked: bool = False) -> JudgeRiskLevel:
    if blocked:
        return JudgeRiskLevel.critical
    order = [JudgeRiskLevel.low, JudgeRiskLevel.medium, JudgeRiskLevel.high, JudgeRiskLevel.critical]
    max_idx = 0
    for lv in levels:
        if lv in order:
            max_idx = max(max_idx, order.index(lv))
    return order[max_idx]
