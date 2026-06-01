-- RAG semantic grounding persistence

CREATE TABLE IF NOT EXISTS rag_groundedness_scores (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    session_id VARCHAR(256),
    groundedness_score DOUBLE PRECISION NOT NULL DEFAULT 0,
    hallucination_risk DOUBLE PRECISION NOT NULL DEFAULT 0,
    supported_sentences INTEGER NOT NULL DEFAULT 0,
    unsupported_sentences INTEGER NOT NULL DEFAULT 0,
    rag_usage_percent DOUBLE PRECISION NOT NULL DEFAULT 0,
    retrieval_quality DOUBLE PRECISION NOT NULL DEFAULT 0,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rag_groundedness_tenant ON rag_groundedness_scores (tenant_id);
CREATE INDEX IF NOT EXISTS idx_rag_groundedness_trace ON rag_groundedness_scores (trace_id);

CREATE TABLE IF NOT EXISTS rag_unsupported_claims (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    claim TEXT NOT NULL,
    sentence_index INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rag_unsupported_tenant ON rag_unsupported_claims (tenant_id);

CREATE TABLE IF NOT EXISTS rag_chunk_attribution (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    sentence TEXT NOT NULL,
    chunk_ids JSONB NOT NULL DEFAULT '[]',
    semantic_similarity DOUBLE PRECISION NOT NULL DEFAULT 0,
    supported BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rag_attribution_trace ON rag_chunk_attribution (trace_id);
