"""Query normalization for cache fingerprinting."""

from __future__ import annotations

from app.cache.retrieval.fingerprint import normalize_query, normalized_fingerprint


def normalize_for_retrieval(query: str) -> str:
    return normalize_query(query)


def query_fingerprint(query: str) -> str:
    return normalized_fingerprint(query)
