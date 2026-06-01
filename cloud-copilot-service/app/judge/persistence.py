"""Persist judge results to PostgreSQL."""

from __future__ import annotations

import uuid

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.judge.schemas import JudgeAggregateResult

logger = get_logger(__name__)


async def persist_judge_result(
    result: JudgeAggregateResult,
    *,
    settings: Settings | None = None,
) -> None:
    try:
        from app.repositories.postgres import get_session_factory
        from app.models.judge_orm import JudgeResultORM

        factory = get_session_factory()
        tenant_uuid = _tenant_uuid(result.tenant_id)
        async with factory() as session:
            if result.decision.hallucination_risk >= 0.5:
                from app.models.judge_orm import HallucinationEventORM

                session.add(
                    HallucinationEventORM(
                        id=uuid.uuid4(),
                        tenant_id=tenant_uuid,
                        trace_id=result.trace_id,
                        score=result.decision.hallucination_risk,
                        reasons={"reasons": result.groundedness.reasons},
                        model=result.metadata.get("model"),
                    )
                )
            for threat in result.security.threats[:5]:
                from app.models.judge_orm import JudgeSecurityEventORM

                session.add(
                    JudgeSecurityEventORM(
                        id=uuid.uuid4(),
                        tenant_id=tenant_uuid,
                        trace_id=result.trace_id,
                        event=threat[:64],
                        severity=result.security.security_risk.value,
                        detail=threat,
                    )
                )
            row = JudgeResultORM(
                id=uuid.uuid4(),
                tenant_id=tenant_uuid,
                trace_id=result.trace_id,
                user_id=result.user_id,
                workflow_id=result.workflow_id,
                session_id=result.session_id,
                approved=result.decision.approved,
                blocked=result.decision.blocked,
                escalated=result.decision.escalated,
                final_score=result.decision.final_score,
                hallucination_risk=result.decision.hallucination_risk,
                risk_level=result.decision.risk_level.value,
                latency_ms=result.decision.judge_latency_ms,
                payload=result.to_public_dict(),
            )
            session.add(row)
            await session.commit()
    except Exception as exc:
        logger.warning("judge_persist_failed", error=str(exc))


def _tenant_uuid(tenant_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(tenant_id))
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_DNS, f"conversys-tenant-{tenant_id}")
