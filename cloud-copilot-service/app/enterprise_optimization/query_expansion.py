"""Lightweight query expansion for retrieval (no LLM)."""

from __future__ import annotations

import re

from app.config.settings import Settings, get_settings

_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "postgresql": ("replication", "WAL", "failover", "HA", "backup", "performance", "tuning"),
    "postgres": ("replication", "WAL", "failover", "HA", "backup"),
    "kubernetes": ("k8s", "helm", "deployment", "ingress", "observability", "HPA"),
    "k8s": ("kubernetes", "helm", "pods", "services"),
    "vmware": ("vsphere", "ESXi", "vCenter", "DRS", "HA"),
    "terraform": ("IaC", "modules", "state", "providers"),
    "observability": ("metrics", "logs", "traces", "Prometheus", "Grafana"),
    "siem": ("security", "SOC", "correlation", "alerts"),
    "finops": ("cost", "billing", "optimization", "rightsizing"),
    "backup": ("restore", "RPO", "RTO", "snapshot"),
    "ha": ("high availability", "failover", "redundancy"),
    "sizing": ("dimensionamento", "capacity", "workload", "resources"),
}


def expand_query_for_retrieval(query: str, *, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    if not getattr(s, "runtime_query_expansion_enabled", True):
        return query
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return query

    q = (query or "").strip()
    if len(q) < 3:
        return q

    low = q.lower()
    extras: list[str] = []
    for key, terms in _EXPANSIONS.items():
        if re.search(rf"\b{re.escape(key)}\b", low, re.I):
            extras.extend(terms[:4])

    if not extras:
        return q

    seen: set[str] = set()
    unique = []
    for t in extras:
        tl = t.lower()
        if tl not in seen and tl not in low:
            seen.add(tl)
            unique.append(t)
    if not unique:
        return q
    return f"{q}\nContexto relacionado: {', '.join(unique[:12])}"
