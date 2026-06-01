"""Unit tests for enterprise RAG governance."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.rag.governance.filters import (
    chunk_allows_grounding,
    filter_generated_content,
    is_likely_generated,
)
from app.rag.governance.ingest_guard import IngestGovernanceError, prepare_ingest_metadata
from app.rag.governance.metadata import enrich_governance_metadata, resolve_logical_collection
from app.rag.governance.policies import classify_retrieval_intent, select_collections
from app.rag.governance.registry import GOVERNED_COLLECTIONS
from app.schemas.rag import RAGChunk


def test_governed_collections_include_non_grounding():
    assert GOVERNED_COLLECTIONS["generated_responses"]["allow_grounding"] is False
    assert GOVERNED_COLLECTIONS["chat_history"]["allow_grounding"] is False


def test_select_collections_architecture():
    cols = select_collections("architecture")
    assert "official_docs" in cols
    assert "generated_responses" not in cols


def test_classify_architecture_intent():
    intent = classify_retrieval_intent("Como dimensionar PostgreSQL HA no Kubernetes?")
    assert intent == "architecture"


def test_block_generated_ingest():
    tid = uuid4()
    with pytest.raises(IngestGovernanceError):
        prepare_ingest_metadata(tid, {"generated_by_ai": True, "document_type": "text"})


def test_enrich_metadata_allow_grounding():
    tid = uuid4()
    meta, coll = prepare_ingest_metadata(
        tid,
        {"document_type": "cloud_runbooks", "module": "cloud"},
        None,
    )
    assert meta["allow_grounding"] is True
    assert meta["generated_by_ai"] is False
    assert coll == "official_docs"
    assert meta["governance_version"] == 1


def test_filter_generated_chunks():
    chunks = [
        RAGChunk(
            id="1",
            score=0.9,
            text="assistant said",
            metadata={"generated_by_ai": True, "document_type": "assistant"},
        ),
        RAGChunk(
            id="2",
            score=0.8,
            text="official doc",
            metadata={
                "allow_grounding": True,
                "generated_by_ai": False,
                "governance_version": 1,
                "authority_score": 0.95,
            },
        ),
    ]
    out = filter_generated_content(chunks)
    assert len(out) == 1
    assert out[0].id == "2"


def test_is_likely_generated_chat_history():
    assert is_likely_generated({"logical_collection": "chat_history"}) is True
    assert chunk_allows_grounding({"logical_collection": "chat_history"}) is False


def test_resolve_logical_collection_system_json():
    assert resolve_logical_collection({"document_type": "system_json"}) == "enterprise_docs"
