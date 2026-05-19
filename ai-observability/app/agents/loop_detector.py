"""Agent workflow loop detection."""

from __future__ import annotations

from dataclasses import dataclass

from app.metrics.registry import metrics


@dataclass(slots=True)
class LoopDetectionResult:
    loop_detected: bool
    reason: str
    step_count: int


class WorkflowLoopDetector:
    """Detect recursive workflows, infinite retries, runaway reasoning."""

    def __init__(
        self,
        max_steps: int = 50,
        max_retries: int = 10,
        window_seconds: int = 300,
    ) -> None:
        self.max_steps = max_steps
        self.max_retries = max_retries
        self.window_seconds = window_seconds
        self._steps: dict[str, int] = {}
        self._retries: dict[str, int] = {}

    def _key(self, tenant_id: str, workflow_id: str) -> str:
        return f"{tenant_id}:{workflow_id}"

    def record_step(self, tenant_id: str, workflow_id: str) -> LoopDetectionResult:
        k = self._key(tenant_id, workflow_id)
        self._steps[k] = self._steps.get(k, 0) + 1
        count = self._steps[k]
        if count > self.max_steps:
            metrics.workflow_loops.labels(tenant_id=tenant_id, workflow_id=workflow_id).inc()
            return LoopDetectionResult(True, "max_workflow_steps_exceeded", count)
        return LoopDetectionResult(False, "ok", count)

    def record_retry(self, tenant_id: str, workflow_id: str) -> LoopDetectionResult:
        k = self._key(tenant_id, workflow_id) + ":retry"
        self._retries[k] = self._retries.get(k, 0) + 1
        count = self._retries[k]
        metrics.workflow_retries.labels(tenant_id=tenant_id, workflow_id=workflow_id).inc()
        if count > self.max_retries:
            metrics.workflow_loops.labels(tenant_id=tenant_id, workflow_id=workflow_id).inc()
            return LoopDetectionResult(True, "max_retries_exceeded", count)
        return LoopDetectionResult(False, "ok", count)

    def reset_workflow(self, tenant_id: str, workflow_id: str) -> None:
        k = self._key(tenant_id, workflow_id)
        self._steps.pop(k, None)
        self._retries.pop(k + ":retry", None)
