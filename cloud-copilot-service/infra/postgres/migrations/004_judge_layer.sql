-- Judge Layer — AI governance persistence

CREATE TABLE IF NOT EXISTS judge_results (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    user_id VARCHAR(128),
    workflow_id VARCHAR(128),
    session_id VARCHAR(256),
    approved BOOLEAN NOT NULL DEFAULT FALSE,
    blocked BOOLEAN NOT NULL DEFAULT FALSE,
    escalated BOOLEAN NOT NULL DEFAULT FALSE,
    final_score DOUBLE PRECISION NOT NULL DEFAULT 0,
    hallucination_risk DOUBLE PRECISION NOT NULL DEFAULT 0,
    risk_level VARCHAR(16) NOT NULL DEFAULT 'low',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_judge_results_tenant ON judge_results (tenant_id);
CREATE INDEX IF NOT EXISTS idx_judge_results_trace ON judge_results (trace_id);
CREATE INDEX IF NOT EXISTS idx_judge_results_created ON judge_results (created_at DESC);

CREATE TABLE IF NOT EXISTS judge_hallucination_events (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    score DOUBLE PRECISION NOT NULL,
    reasons JSONB NOT NULL DEFAULT '[]',
    model VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_judge_halluc_tenant ON judge_hallucination_events (tenant_id);

CREATE TABLE IF NOT EXISTS judge_security_events (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    event VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_judge_sec_tenant ON judge_security_events (tenant_id);
