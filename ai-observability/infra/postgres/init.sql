CREATE DATABASE ai_observability;

\c ai_observability;

CREATE TABLE IF NOT EXISTS telemetry_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    trace_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(128),
    workflow_id VARCHAR(256),
    session_id VARCHAR(256),
    event_type VARCHAR(128) NOT NULL,
    severity VARCHAR(32) NOT NULL DEFAULT 'info',
    service VARCHAR(64) NOT NULL DEFAULT 'cloud-copilot',
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_telemetry_tenant_created ON telemetry_events (tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_telemetry_trace ON telemetry_events (trace_id);

CREATE TABLE IF NOT EXISTS security_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    trace_id VARCHAR(64) NOT NULL,
    severity VARCHAR(32) NOT NULL,
    event VARCHAR(128) NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_security_tenant ON security_events (tenant_id, created_at DESC);
