"""Cosine similarity scoring and tiered reuse policy for semantic retrieval cache."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum


class ReuseTier(StrEnum):
    none = "none"
    intent = "intent"
    partial = "partial"
    high = "high"
    exact = "exact"


@dataclass(frozen=True)
class SimilarityMatch:
    cache_key: str
    score: float
    tier: ReuseTier


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0 or nb <= 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def classify_reuse_tier(
    score: float,
    *,
    exact_threshold: float = 0.95,
    high_threshold: float = 0.90,
    partial_threshold: float = 0.85,
    intent_threshold: float = 0.80,
) -> ReuseTier:
    if score >= exact_threshold:
        return ReuseTier.exact
    if score >= high_threshold:
        return ReuseTier.high
    if score >= partial_threshold:
        return ReuseTier.partial
    if score >= intent_threshold:
        return ReuseTier.intent
    return ReuseTier.none
