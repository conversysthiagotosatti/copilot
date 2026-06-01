"""Planner agent — execution plan with dependencies and rollback hints."""

from __future__ import annotations

from app.intent.schemas import EnterpriseIntent, IntentClassification
from app.intent.workflow import WorkflowOrchestrationEngine
from app.runtime.state import AgentRuntimeState


class PlannerRuntimeAgent:
    name = "planner"

    def __init__(self) -> None:
        self._workflows = WorkflowOrchestrationEngine()

    async def run(self, state: AgentRuntimeState) -> dict:
        task = state.get("task", "")
        intent = state.get("intent_result") or {}
        classification = IntentClassification(
            intent=EnterpriseIntent(intent.get("intent", "general_knowledge")),
            confidence=float(intent.get("confidence", 0.5)),
        )
        _, detected_wf = self._workflows.detect(task, classification)
        workflow_id = intent.get("workflow_id_detected") or detected_wf

        base_steps = [
            {"step": "validate_tenant", "agent": "security", "depends_on": []},
            {"step": "validate_capacity", "agent": "capacity", "depends_on": ["validate_tenant"]},
        ]

        if intent.get("requires_rag"):
            base_steps.append(
                {"step": "rag_retrieval", "agent": "rag", "depends_on": ["validate_tenant"]}
            )

        if intent.get("requires_tools"):
            base_steps.extend(
                [
                    {
                        "step": "generate_terraform",
                        "agent": "terraform",
                        "depends_on": ["validate_capacity"],
                    },
                    {
                        "step": "approval_gate",
                        "agent": "approval",
                        "depends_on": ["generate_terraform"],
                    },
                    {
                        "step": "execute_tools",
                        "agent": "tools",
                        "depends_on": ["approval_gate"],
                    },
                ]
            )

        base_steps.extend(
            [
                {"step": "validate_output", "agent": "validation", "depends_on": ["execute_tools"]},
                {"step": "notify", "agent": "observability", "depends_on": ["validate_output"]},
            ]
        )

        rollback = [
            {"on_failure": "execute_tools", "action": "rollback_terraform"},
            {"on_failure": "approval_gate", "action": "abort_no_changes"},
        ]

        return {
            "workflow_type": workflow_id or "generic",
            "steps": base_steps,
            "rollback_paths": rollback,
            "parallel_groups": [["validate_tenant", "rag_retrieval"]]
            if intent.get("requires_rag")
            else [],
        }
