"""Semantic fingerprinting and query normalization for retrieval cache."""

from __future__ import annotations

import hashlib
import re

_WS = re.compile(r"\s+")


def normalize_query(query: str) -> str:
    """Lowercase, collapse whitespace, trim for exact + semantic fingerprint."""
    q = (query or "").strip().lower()
    q = _WS.sub(" ", q)
    return q[:2000]

_STOPWORDS = frozenset(
    {
        "a",
        "o",
        "os",
        "as",
        "de",
        "da",
        "do",
        "dos",
        "das",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "um",
        "uma",
        "uns",
        "umas",
        "e",
        "ou",
        "para",
        "por",
        "com",
        "sem",
        "the",
        "a",
        "an",
        "and",
        "or",
        "to",
        "for",
        "of",
        "in",
        "on",
        "is",
        "are",
        "how",
        "what",
        "como",
        "qual",
        "quais",
    }
)

_TOKEN = re.compile(r"[a-z0-9]+", re.I)


def semantic_normalize(query: str) -> str:
    """Lowercase, strip stopwords, collapse whitespace — Layer 2 matching."""
    base = normalize_query(query)
    tokens = _TOKEN.findall(base)
    kept = [t.lower() for t in tokens if t.lower() not in _STOPWORDS and len(t) > 1]
    return " ".join(kept)[:1500]


def semantic_signature(query: str) -> str:
    """Stable retrieval signature after semantic normalization."""
    norm = semantic_normalize(query)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]


def normalized_fingerprint(query: str) -> str:
    """Alias for exact normalized key (Layer 2)."""
    return semantic_signature(query)
