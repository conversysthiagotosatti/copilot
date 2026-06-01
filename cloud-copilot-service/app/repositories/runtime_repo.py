"""Repository for agent runtime persistence."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.runtime_orm import (
    AgentApprovalORM,
    AgentAuditLogORM,
    AgentCheckpointORM,
    AgentWorkflowRunORM,
    RuntimeBase,
)


async def ensure_runtime_tables(session: AsyncSession) -> None:
    conn = await session.connection()
    await conn.run_sync(RuntimeBase.metadata.create_all)


class RuntimeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_workflow_run(
        self,
        *,
        workflow_id: str,
        tenant_id: str,
        user_id: str,
        session_id: str,
        trace_id: str,
        task: str,
        workflow_type: str = "generic",
        status: str = "running",
    ) -> AgentWorkflowRunORM:
        row = AgentWorkflowRunORM(
            id=workflow_id,
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
            trace_id=trace_id,
            workflow_type=workflow_type,
            status=status,
            task=task,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return row

    async def update_workflow_status(
        self,
        workflow_id: str,
        *,
        status: str,
        state_snapshot: dict[str, Any] | None = None,
    ) -> None:
        row = await self._session.get(AgentWorkflowRunORM, workflow_id)
        if not row:
            return
        row.status = status
        if state_snapshot is not None:
            row.state_snapshot = state_snapshot
        row.updated_at = datetime.now(timezone.utc)
        await self._session.commit()

    async def get_workflow(self, workflow_id: str) -> AgentWorkflowRunORM | None:
        return await self._session.get(AgentWorkflowRunORM, workflow_id)

    async def create_approval(
        self,
        *,
        workflow_id: str,
        tenant_id: str,
        risk_level: str,
        reason: str,
    ) -> AgentApprovalORM:
        approval_id = f"apr-{uuid.uuid4().hex[:16]}"
        row = AgentApprovalORM(
            id=approval_id,
            workflow_id=workflow_id,
            tenant_id=tenant_id,
            risk_level=risk_level,
            status="pending",
            reason=reason,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        return row

    async def decide_approval(
        self,
        approval_id: str,
        *,
        approved: bool,
        decided_by: str,
        comment: str | None = None,
    ) -> AgentApprovalORM | None:
        row = await self._session.get(AgentApprovalORM, approval_id)
        if not row:
            return None
        row.status = "approved" if approved else "rejected"
        row.decided_by = decided_by
        row.comment = comment
        row.decided_at = datetime.now(timezone.utc)
        await self._session.commit()
        await self._session.refresh(row)
        return row

    async def get_approval(self, approval_id: str) -> AgentApprovalORM | None:
        return await self._session.get(AgentApprovalORM, approval_id)

    async def append_audit(
        self,
        *,
        workflow_id: str,
        tenant_id: str,
        trace_id: str,
        event: str,
        agent: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            AgentAuditLogORM(
                id=f"aud-{uuid.uuid4().hex[:16]}",
                workflow_id=workflow_id,
                tenant_id=tenant_id,
                trace_id=trace_id,
                event=event,
                agent=agent,
                payload=payload or {},
            )
        )
        await self._session.commit()

    async def save_checkpoint(
        self,
        *,
        workflow_id: str,
        tenant_id: str,
        checkpoint_data: dict[str, Any],
        awaiting_approval: bool = False,
        checkpoint_ns: str = "",
    ) -> None:
        cid = f"ckpt-{workflow_id}"
        existing = await self._session.get(AgentCheckpointORM, cid)
        if existing:
            existing.checkpoint_data = checkpoint_data
            existing.awaiting_approval = awaiting_approval
        else:
            self._session.add(
                AgentCheckpointORM(
                    id=cid,
                    workflow_id=workflow_id,
                    tenant_id=tenant_id,
                    checkpoint_ns=checkpoint_ns,
                    checkpoint_data=checkpoint_data,
                    awaiting_approval=awaiting_approval,
                )
            )
        await self._session.commit()

    async def load_checkpoint(self, workflow_id: str) -> dict[str, Any] | None:
        cid = f"ckpt-{workflow_id}"
        row = await self._session.get(AgentCheckpointORM, cid)
        return row.checkpoint_data if row else None

    async def list_pending_approvals(self, tenant_id: str) -> list[AgentApprovalORM]:
        q = (
            select(AgentApprovalORM)
            .where(
                AgentApprovalORM.tenant_id == tenant_id,
                AgentApprovalORM.status == "pending",
            )
            .order_by(AgentApprovalORM.created_at.desc())
        )
        return list((await self._session.execute(q)).scalars().all())
