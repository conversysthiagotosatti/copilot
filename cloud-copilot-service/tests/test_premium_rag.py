"""Tests for premium RAG semantic chunking and hierarchical structure."""

from __future__ import annotations

from app.rag.parsers.structure import parse_structural_document
from app.rag.premium_chunking.contextual import build_contextual_text
from app.rag.premium_chunking.hierarchical import build_parent_child_chunks
from app.rag.premium_chunking.semantic_engine import SemanticChunkingEngine
from app.rag.processors.cleaning import semantic_clean
from app.rag.processors.metadata_enrichment import enrich_chunk_metadata
from app.rag.models.chunk import ChunkLevel, PremiumChunk, new_chunk_id, utc_now_iso


def test_parse_structural_document_headings():
    text = "# Networking\n\nPara A.\n\n## Service Mesh\n\nMesh controla tráfego.\n\nMais um parágrafo."
    sections = parse_structural_document(text)
    assert len(sections) >= 2
    assert any("Service Mesh" in s.title for s in sections)


def test_semantic_chunking_splits_on_low_similarity():
    doc = """# Tópico A

Kubernetes orquestra containers em clusters distribuídos.

O scheduler coloca pods nos nodes com recursos disponíveis.

# Tópico B

Receitas de bolo de chocolate com fermento e ovos.

O forno deve estar a 180 graus por 40 minutos."""

    sections = parse_structural_document(semantic_clean(doc))
    engine = SemanticChunkingEngine(similarity_threshold=0.99, min_chunk_chars=50)
    chunks = engine.chunk_document(sections)
    assert len(chunks) >= 2


def test_contextual_breadcrumb():
    ctx = build_contextual_text(
        "Service mesh controla tráfego",
        document_name="Kubernetes",
        section="Networking",
        subsection="Service Mesh",
        title="Intro",
    )
    assert "Kubernetes" in ctx
    assert "Networking" in ctx
    assert "Service mesh controla tráfego" in ctx


def test_parent_child_hierarchy():
    from app.rag.premium_chunking.semantic_engine import SemanticChunk

    semantic = [
        SemanticChunk(
            text="A" * 500 + "\n\n" + "B" * 500,
            paragraph_count=2,
            section="Sec",
            subsection="",
            title="T",
            content_type="prose",
        ),
        SemanticChunk(
            text="C" * 1200,
            paragraph_count=1,
            section="Sec2",
            subsection="",
            title="T2",
            content_type="prose",
        ),
    ]
    parents, children = build_parent_child_chunks(
        semantic,
        document_id="doc-1",
        document_name="Doc Test",
        source_type="text",
    )
    assert parents
    assert children
    assert all(c.level == ChunkLevel.CHILD for c in children)
    assert all(p.level == ChunkLevel.PARENT for p in parents)
    assert all(c.parent_id for c in children)


def test_metadata_enrichment_keywords():
    chunk = PremiumChunk(
        chunk_id=new_chunk_id(),
        parent_id="p",
        document_id="d",
        document_name="K8s",
        section="Net",
        subsection="",
        title="Mesh",
        summary="",
        tags=[],
        keywords=[],
        content="Kubernetes service mesh sidecar proxy istio",
        content_type="prose",
        semantic_context="",
        source_type="text",
        created_at=utc_now_iso(),
        embedding_model="test",
        language="pt",
        version=1,
        level=ChunkLevel.CHILD,
    )
    enrich_chunk_metadata(chunk)
    assert "kubernetes" in chunk.keywords or "service" in chunk.keywords
    assert chunk.summary
