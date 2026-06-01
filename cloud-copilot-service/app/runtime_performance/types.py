"""Runtime performance pipeline types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PipelineMode = Literal["fast", "deep"]


@dataclass(frozen=True)
class PipelinePlan:
    mode: PipelineMode
    retrieve_k: int
    llm_k: int
    max_context_tokens: int
    max_chunks: int
    hybrid_enabled: bool
    cross_encoder_enabled: bool
    semantic_rerank_enabled: bool
    query_expansion_enabled: bool
    multi_query_enabled: bool
    premium_compression: bool
    governance_full: bool
    lightweight_rerank_only: bool
    mmr_enabled: bool
    early_authority_filter: bool
