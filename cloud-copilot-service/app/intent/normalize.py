"""Query normalization for consistent intent matching."""

from __future__ import annotations

import re
import unicodedata

_MULTI_SPACE = re.compile(r"\s+")
_PUNCT_TRIM = re.compile(r"^[\s\?\!\.\,]+|[\s\?\!\.\,]+$")


def normalize_query(text: str, *, max_len: int = 4000) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    nf = unicodedata.normalize("NFKC", raw)
    nf = _MULTI_SPACE.sub(" ", nf)
    nf = _PUNCT_TRIM.sub("", nf)
    if len(nf) > max_len:
        nf = nf[:max_len]
    return nf.lower()
