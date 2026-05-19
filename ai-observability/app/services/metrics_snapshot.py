"""Read current Prometheus counter/gauge values for a tenant."""

from __future__ import annotations

from prometheus_client import REGISTRY


def prometheus_tenant_snapshot(tenant_id: str) -> dict[str, float]:
    """Aggregate counter totals and gauge values for a tenant (no histogram buckets)."""
    totals: dict[str, float] = {}
    for metric in REGISTRY.collect():
        if not metric.name.startswith("ai_"):
            continue
        for sample in metric.samples:
            name = sample.name
            if name.endswith("_bucket") or name.endswith("_created"):
                continue
            labels = sample.labels
            tid = labels.get("tenant_id")
            if tid is not None and tid != tenant_id:
                continue
            if not (name.endswith("_total") or name.endswith("_sum") or metric.type == "gauge"):
                continue
            key = name
            if labels:
                parts = [f"{k}={v}" for k, v in sorted(labels.items()) if k != "tenant_id"]
                if parts:
                    key = f"{name}{{{','.join(parts)}}}"
            totals[key] = float(sample.value)
    return dict(sorted(totals.items()))
