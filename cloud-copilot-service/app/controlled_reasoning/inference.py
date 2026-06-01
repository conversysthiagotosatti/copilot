"""Inference validation — acceptable architectural inference vs hard claims."""

from __future__ import annotations

import re

_ACCEPTABLE = re.compile(
    r"(normalmente|tipicamente|em\s+geral|pr[aá]tica\s+comum|"
    r"recomenda-se|pode-se\s+considerar|como\s+recomenda[cç][aã]o)",
    re.I,
)

_HARD = re.compile(
    r"(seu\s+ambiente|voc[eê]\s+tem|instalado\s+na\s+sua|"
    r"confirmado\s+no\s+seu|exatamente\s+\d+\s*(gb|nodes?))",
    re.I,
)


def is_acceptable_architectural_inference(sentence: str) -> bool:
    s = (sentence or "").strip()
    if not s:
        return False
    if _HARD.search(s):
        return False
    return bool(_ACCEPTABLE.search(s))


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]
