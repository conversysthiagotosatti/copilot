from app.services.hallucination import HallucinationAnalyzer


def test_hallucination_long_reply_no_rag():
    a = HallucinationAnalyzer()
    r = a.analyze(
        tenant_id="t1",
        trace_id="x",
        reply="A" * 300,
        rag_chunks_used=0,
        avg_similarity=0.0,
    )
    assert r.detected is True
