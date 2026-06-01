"""Agent runtime executor — async workflow execution with persistence."""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.repositories.postgres import get_session_factory
from app.repositories.runtime_repo import RuntimeRepository, ensure_runtime_tables
from app.runtime.checkpoints import get_checkpointer, redis_save_workflow_state
from app.runtime.graph import compile_runtime_graph
from app.runtime.schemas import RuntimeExecuteRequest, RuntimeExecuteResponse
from app.runtime.state import AgentRuntimeState
from app.runtime.telemetry import (
    RUNTIME_APPROVALS,
    RUNTIME_SECURITY_BLOCKS,
    RUNTIME_WORKFLOWS,
)

logger = get_logger(__name__)


class AgentRuntimeExecutor:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._graph = compile_runtime_graph(checkpointer=get_checkpointer())

    def _initial_state(self, req: RuntimeExecuteRequest) -> AgentRuntimeState:
        workflow_id = req.workflow_id or f"wf-{uuid.uuid4().hex[:16]}"
        trace_id = f"trace-{uuid.uuid4().hex[:12]}"
        return AgentRuntimeState(
            tenant_id=str(req.tenant_id),
            user_id=req.user_id,
            session_id=req.session_id,
            workflow_id=workflow_id,
            trace_id=trace_id,
            task=req.task,
            messages=[],
            context=[],
            tool_results=[],
            security_flags=[],
            artifacts=[],
            execution_plan=[],
            telemetry={"started_at": time.perf_counter()},
            retry_count=0,
            max_retries=3,
            status="running",
        )

    async def execute(
        self,
        req: RuntimeExecuteRequest,
        *,
        thread_config: dict[str, Any] | None = None,
    ) -> RuntimeExecuteResponse:
        state_in = self._initial_state(req)
        workflow_id = state_in["workflow_id"]
        trace_id = state_in["trace_id"]
        tenant_id = state_in["tenant_id"]

        config = thread_config or {
            "configurable": {"thread_id": f"{tenant_id}:{workflow_id}"}
        }

        factory = get_session_factory(self._settings)
        async with factory() as session:
            await ensure_runtime_tables(session)
            repo = RuntimeRepository(session)
            await repo.create_workflow_run(
                workflow_id=workflow_id,
                tenant_id=tenant_id,
                user_id=req.user_id,
                session_id=req.session_id,
                trace_id=trace_id,
                task=req.task,
                workflow_type=req.metadata.get("workflow_type", "generic"),
            )
            await repo.append_audit(
                workflow_id=workflow_id,
                tenant_id=tenant_id,
                trace_id=trace_id,
                event="workflow.started",
                agent="runtime",
                payload={"task": req.task[:500]},
            )

        try:
            final = await self._graph.ainvoke(state_in, config=config)
        except Exception as exc:
            logger.exception("runtime_execute_failed", workflow_id=workflow_id)
            async with factory() as session:
                repo = RuntimeRepository(session)
                await repo.update_workflow_status(workflow_id, status="failed")
            RUNTIME_WORKFLOWS.labels(tenant_id=tenant_id, status="failed").inc()
            raise

        await self._persist_completion(repo_factory=factory, final=final)

        if final.get("blocked"):
            RUNTIME_SECURITY_BLOCKS.labels(tenant_id=tenant_id).inc()

        status = final.get("status", "completed")
        RUNTIME_WORKFLOWS.labels(tenant_id=tenant_id, status=status).inc()

        approval_id = None
        if final.get("awaiting_approval") and final.get("approval_status") == "pending":
            async with factory() as session:
                repo = RuntimeRepository(session)
                apr = await repo.create_approval(
                    workflow_id=workflow_id,
                    tenant_id=tenant_id,
                    risk_level=final.get("risk_level", "high"),
                    reason="Destructive tools require approval",
                )
                approval_id = apr.id
                final["approval_id"] = approval_id
                RUNTIME_APPROVALS.labels(tenant_id=tenant_id, status="pending").inc()
                await repo.save_checkpoint(
                    workflow_id=workflow_id,
                    tenant_id=tenant_id,
                    checkpoint_data=dict(final),
                    awaiting_approval=True,
                )

        await redis_save_workflow_state(workflow_id, tenant_id, dict(final))

        return RuntimeExecuteResponse(
            workflow_id=workflow_id,
            trace_id=trace_id,
            status=status,
            blocked=bool(final.get("blocked")),
            awaiting_approval=bool(final.get("awaiting_approval")),
            approval_id=approval_id or final.get("approval_id"),
            response=final.get("response"),
            state=self._public_state(final),
        )

    async def resume_after_approval(
        self,
        *,
        workflow_id: str,
        tenant_id: str,
        approved: bool,
        decided_by: str,
    ) -> RuntimeExecuteResponse:
        factory = get_session_factory(self._settings)
        async with factory() as session:
            repo = RuntimeRepository(session)
            ckpt = await repo.load_checkpoint(workflow_id)
            if not ckpt:
                raise ValueError("Checkpoint not found")
            approval_id = ckpt.get("approval_id")
            if approval_id:
                await repo.decide_approval(
                    approval_id,
                    approved=approved,
                    decided_by=decided_by,
                )

        if not approved:
            ckpt["status"] = "rejected"
            ckpt["approval_status"] = "rejected"
            ckpt["response"] = "Execução rejeitada pelo aprovador."
            RUNTIME_APPROVALS.labels(tenant_id=tenant_id, status="rejected").inc()
            return RuntimeExecuteResponse(
                workflow_id=workflow_id,
                trace_id=ckpt.get("trace_id", ""),
                status="rejected",
                response=ckpt["response"],
                state=self._public_state(ckpt),
            )

        ckpt["approval_status"] = "approved"
        ckpt["awaiting_approval"] = False
        from app.runtime.graph import (
            audit_node,
            finalize_node,
            observability_node,
            tools_node,
            validation_node,
        )

        final = ckpt
        for node_fn in (
            tools_node,
            validation_node,
            observability_node,
            audit_node,
            finalize_node,
        ):
            final = await node_fn(final)
        await self._persist_completion(repo_factory=factory, final=final)
        RUNTIME_APPROVALS.labels(tenant_id=tenant_id, status="approved").inc()
        return RuntimeExecuteResponse(
            workflow_id=workflow_id,
            trace_id=final.get("trace_id", ""),
            status=final.get("status", "completed"),
            response=final.get("response"),
            state=self._public_state(final),
        )

    async def _persist_completion(self, *, repo_factory, final: dict) -> None:
        async with repo_factory() as session:
            repo = RuntimeRepository(session)
            await repo.update_workflow_status(
                final["workflow_id"],
                status=final.get("status", "completed"),
                state_snapshot=self._public_state(final),
            )
            await repo.append_audit(
                workflow_id=final["workflow_id"],
                tenant_id=final["tenant_id"],
                trace_id=final.get("trace_id", ""),
                event="workflow.finished",
                agent="audit",
                payload={"status": final.get("status")},
            )

    @staticmethod
    def _public_state(state: dict) -> dict:
        keys = (
            "tenant_id",
            "workflow_id",
            "trace_id",
            "status",
            "blocked",
            "risk_level",
            "requires_rag",
            "requires_tools",
            "awaiting_approval",
            "approval_id",
            "response",
            "intent_result",
            "security_result",
            "validation_result",
            "telemetry",
        )
        return {k: state[k] for k in keys if k in state}
