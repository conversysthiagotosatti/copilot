"""Operational query intent clusters for retrieval reuse (no LLM)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.cache.retrieval.fingerprint import semantic_normalize
from app.rag.intent_detection import QueryIntent, detect_intent

_CLUSTER_PATTERNS: dict[str, tuple[str, ...]] = {
    "vm_creation": (
        r"\b(criar|create|provision|provisionar|deploy|nova|new)\b.*\b(vm|virtual machine|servidor|server)\b",
        r"\b(vm|virtual machine)\b.*\b(criar|create|provision|deploy)\b",
    ),
    "vmware_ops": (
        r"\bvmware\b",
        r"\bvsphere\b",
        r"\besxi\b",
    ),
    "terraform_iac": (
        r"\bterraform\b",
        r"\b\.tf\b",
        r"\biac\b",
    ),
    "kubernetes_ops": (
        r"\bkubernetes\b",
        r"\bk8s\b",
        r"\bhelm\b",
        r"\bpod\b.*\b(crash|restart|error|falha)\b",
    ),
    "proxmox_ops": (
        r"\bproxmox\b",
        r"\bpve\b",
    ),
    "backup_recovery": (
        r"\b(backup|restore|recupera|snapshot)\b",
    ),
    "network_troubleshoot": (
        r"\b(rede|network|dns|firewall|vpn|latencia|latency)\b",
        r"\b(conectividade|connectivity|timeout)\b",
    ),
    "greenlake_finops": (
        r"\b(greenlake|hpe)\b",
        r"\b(finops|custo|cost|billing)\b",
    ),
    "ansible_automation": (
        r"\bansible\b",
        r"\bplaybook\b",
    ),
}


@dataclass(frozen=True, slots=True)
class IntentClusterMatch:
    cluster_id: str
    confidence: float


def resolve_intent_cluster(query: str) -> IntentClusterMatch | None:
    """Map query to operational cluster for Layer 4 cache reuse."""
    q = (query or "").strip()
    if not q:
        return None

    norm = semantic_normalize(q)
    best_id: str | None = None
    best_score = 0.0

    for cluster_id, patterns in _CLUSTER_PATTERNS.items():
        hits = sum(1 for p in patterns if re.search(p, norm, re.I))
        if hits <= 0:
            continue
        score = min(1.0, 0.55 + hits * 0.22)
        if score > best_score:
            best_score = score
            best_id = cluster_id

    if best_id:
        return IntentClusterMatch(cluster_id=best_id, confidence=best_score)

    intent = detect_intent(q)
    fallback = f"intent_{intent.intent.value}"
    return IntentClusterMatch(cluster_id=fallback, confidence=max(0.35, intent.complexity * 0.5))


def cluster_cache_suffix(cluster_id: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", cluster_id.lower())[:48]
    return f"icl:{safe}"
