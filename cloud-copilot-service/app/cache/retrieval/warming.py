"""Proactive retrieval cache warming for frequent operational queries."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from app.cache.retrieval.manager import get_retrieval_cache
from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.rag.pipeline.orchestrator import retrieve_via_pipeline

logger = get_logger(__name__)

DEFAULT_WARM_QUERIES: tuple[str, ...] = (
    "Como provisionar uma VM no VMware?",
    "create virtual machine vsphere",
    "deploy new server vmware",
    "Template Terraform para rede na cloud",
    "terraform vpc subnet example",
    "Runbook de incidente Kubernetes pod crash",
    "kubernetes pod oom troubleshooting",
    "Procedimento backup Proxmox",
    "proxmox backup restore vm",
    "Politica de seguranca cloud HPE GreenLake",
    "FinOps custo estimado workload",
    "ansible playbook deploy nginx",
    "vmware network latency troubleshooting",
)


async def warm_retrieval_cache(
    tenant_id: UUID,
    queries: list[str] | None = None,
    *,
    collection: str | None = None,
    metadata_filters: dict[str, Any] | None = None,
    openai_api_key: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run retrieval for common queries so results land in Redis cache."""
    s = settings or get_settings()
    cache = get_retrieval_cache(s)
    qs = queries or list(DEFAULT_WARM_QUERIES)
    warmed = 0
    errors = 0

    sem = asyncio.Semaphore(max(1, getattr(s, "rag_cache_warm_parallel", 3)))

    async def _warm_one(q: str) -> None:
        nonlocal warmed, errors
        async with sem:
            try:
                lookup = await cache.get(
                    tenant_id,
                    q,
                    collection=collection,
                    metadata_filters=metadata_filters,
                    retrieve_k=s.rag_retrieve_top_k,
                    llm_k=s.rag_llm_top_k,
                    openai_api_key=openai_api_key,
                )
                if lookup.hit:
                    warmed += 1
                    return
                chunks = await asyncio.to_thread(
                    retrieve_via_pipeline,
                    tenant_id,
                    q,
                    collection=collection,
                    metadata_filters=metadata_filters,
                    openai_api_key=openai_api_key,
                    settings=s,
                )
                await cache.set(
                    tenant_id,
                    q,
                    chunks,
                    collection=collection,
                    metadata_filters=metadata_filters,
                    retrieve_k=s.rag_retrieve_top_k,
                    llm_k=s.rag_llm_top_k,
                    openai_api_key=openai_api_key,
                )
                warmed += 1
            except Exception as exc:
                errors += 1
                logger.warning("cache_warm_query_failed", query=q[:80], error=str(exc))

    await asyncio.gather(*[_warm_one(q) for q in qs])

    logger.info("retrieval_cache_warm_complete", warmed=warmed, errors=errors, total=len(qs))
    return {"warmed": warmed, "errors": errors, "total": len(qs)}
