-- Agent runtime: workflows, approvals, audit, checkpoints

CREATE TABLE IF NOT EXISTS agent_runtime_workflow_runs (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    session_id VARCHAR(128) NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    workflow_type VARCHAR(64) NOT NULL DEFAULT 'generic',
    status VARCHAR(32) NOT NULL,
    task TEXT NOT NULL,
    state_snapshot JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ar_workflows_tenant ON agent_runtime_workflow_runs (tenant_id);
CREATE INDEX IF NOT EXISTS idx_ar_workflows_status ON agent_runtime_workflow_runs (status);

CREATE TABLE IF NOT EXISTS agent_runtime_approvals (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL,
    tenant_id VARCHAR(64) NOT NULL,
    risk_level VARCHAR(16) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    reason TEXT,
    decided_by VARCHAR(128),
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ar_approvals_tenant_status ON agent_runtime_approvals (tenant_id, status);

CREATE TABLE IF NOT EXISTS agent_runtime_audit_logs (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL,
    tenant_id VARCHAR(64) NOT NULL,
    trace_id VARCHAR(128) NOT NULL,
    event VARCHAR(64) NOT NULL,
    agent VARCHAR(64),
    payload JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ar_audit_workflow ON agent_runtime_audit_logs (workflow_id);
CREATE INDEX IF NOT EXISTS idx_ar_audit_tenant ON agent_runtime_audit_logs (tenant_id);

CREATE TABLE IF NOT EXISTS agent_runtime_checkpoints (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL,
    tenant_id VARCHAR(64) NOT NULL,
    checkpoint_ns VARCHAR(128) NOT NULL DEFAULT '',
    checkpoint_data JSONB NOT NULL,
    awaiting_approval BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ar_ckpt_workflow ON agent_runtime_checkpoints (workflow_id);
