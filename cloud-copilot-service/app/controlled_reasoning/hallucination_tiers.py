"""Hallucination tiers — separate inference from dangerous fabrication."""

from __future__ import annotations

import re

from app.controlled_reasoning.types import HallucinationTier

_HIGH_PATTERNS = re.compile(
    r"("
    r"seu\s+ambiente\s+suporta\s+exatamente|"
    r"voc[eê]\s+tem\s+\d+\s+(nodes?|pods?|inst[aâ]ncias)|"
    r"a\s+vers[aã]o\s+instalada\s+[eé]\s+\d|"
    r"confirmado\s+que\s+seu|"
    r"medimos\s+exatamente|"
    r"produto\s+['\"]?\w+['\"]?\s+suporta\s+nativamente|"
    r"\d+\s*(gb|tb|mb/s|req/s|qps|rps)\s+(exatos?|confirmados?)|"
    r"100%\s+garantido\s+que|"
    r"documenta[cç][aã]o\s+oficial\s+confirma\s+que\s+seu"
    r")",
    re.I,
)

_MEDIUM_PATTERNS = re.compile(
    r"("
    r"aproximadamente\s+\d+|"
    r"estimamos\s+\d+|"
    r"topologia\s+prov[aá]vel|"
    r"cerca\s+de\s+\d+\s*(gb|vcpu|nodes?)"
    r")",
    re.I,
)

_LOW_PATTERNS = re.compile(
    r"("
    r"normalmente\s+em\s+produ[cç][aã]o|"
    r"pr[aá]tica\s+comum|"
    r"recomenda[cç][aã]o\s+arquitetural|"
    r"como\s+recomenda[cç][aã]o|"
    r"best\s+practice|"
    r"tipicamente\s+em\s+clusters|"
    r"em\s+ambientes\s+enterprise"
    r")",
    re.I,
)


def classify_hallucination_tier(
    reply: str,
    *,
    response_type: str = "factual",
) -> HallucinationTier:
    text = (reply or "").strip()
    if not text:
        return HallucinationTier.high
    if _HIGH_PATTERNS.search(text):
        return HallucinationTier.high
    if _MEDIUM_PATTERNS.search(text):
        return HallucinationTier.medium
    if response_type in ("architecture", "sizing", "recommendation", "best_practice"):
        if _LOW_PATTERNS.search(text) or len(text) > 80:
            return HallucinationTier.low
    return HallucinationTier.medium if len(text) > 200 else HallucinationTier.low


def has_hard_ungrounded_claims(reply: str) -> bool:
    return bool(_HIGH_PATTERNS.search(reply or ""))
