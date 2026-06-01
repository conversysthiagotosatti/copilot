"""Prometheus metrics for agent runtime."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

RUNTIME_WORKFLOWS = Counter(
    "cloud_copilot_runtime_workflows_total",
    "Agent runtime workflow executions",
    ["tenant_id", "status"],
)

RUNTIME_NODE_LATENCY = Histogram(
    "cloud_copilot_runtime_node_latency_seconds",
    "LangGraph node execution latency",
    ["node"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)

RUNTIME_APPROVALS = Counter(
    "cloud_copilot_runtime_approvals_total",
    "Approval gate events",
    ["tenant_id", "status"],
)

RUNTIME_SECURITY_BLOCKS = Counter(
    "cloud_copilot_runtime_security_blocks_total",
    "Requests blocked by security agent",
    ["tenant_id"],
)
