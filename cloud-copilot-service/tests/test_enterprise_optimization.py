"""Unit tests for enterprise runtime optimization layer."""

from app.config.settings import Settings
from app.enterprise_optimization.query_expansion import expand_query_for_retrieval
from app.enterprise_optimization.retrieval_boost import apply_enterprise_retrieval_boost
from app.enterprise_optimization.top_k import resolve_enterprise_top_k
from app.schemas.rag import RAGChunk


def test_expand_query_postgresql():
    s = Settings(runtime_enterprise_optimization_enabled=True, runtime_query_expansion_enabled=True)
    out = expand_query_for_retrieval("Como configurar PostgreSQL HA?", settings=s)
    assert "replication" in out.lower() or "WAL" in out


def test_dynamic_top_k_architecture():
    s = Settings(
        runtime_enterprise_optimization_enabled=True,
        runtime_dynamic_top_k_enabled=True,
        rag_retrieve_top_k_max=20,
        rag_llm_top_k_max=15,
    )
    retrieve_k, llm_k, stats = resolve_enterprise_top_k(
        settings=s,
        query="arquitetura kubernetes sizing",
        metadata={"governance_intent": "architecture"},
    )
    assert retrieve_k >= 5
    assert llm_k >= 3
    assert "retrieve_k" in stats


def test_retrieval_boost_official_docs():
    s = Settings(runtime_enterprise_optimization_enabled=True)
    chunks = [
        RAGChunk(
            id="1",
            text="doc",
            score=0.5,
            metadata={"governance_collection": "official_docs"},
        ),
        RAGChunk(
            id="2",
            text="gen",
            score=0.55,
            metadata={"governance_collection": "generated"},
        ),
    ]
    boosted = apply_enterprise_retrieval_boost(chunks, "test", settings=s)
    assert boosted[0].metadata["governance_collection"] == "official_docs"
    assert boosted[0].score >= boosted[1].score
