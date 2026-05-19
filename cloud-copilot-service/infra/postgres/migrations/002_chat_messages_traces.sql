-- Mensagens e traces de chat (paridade com CopilotSession/Message/Trace do Django)

ALTER TABLE chat_sessions
    ADD COLUMN IF NOT EXISTS external_session_id VARCHAR(256);

CREATE INDEX IF NOT EXISTS ix_chat_sessions_tenant_external
    ON chat_sessions (tenant_id, external_session_id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    session_id UUID NOT NULL REFERENCES chat_sessions (id) ON DELETE CASCADE,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    tokens BIGINT,
    prompt_tokens BIGINT,
    completion_tokens BIGINT,
    llm_model VARCHAR(128) NOT NULL DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_chat_messages_session ON chat_messages (session_id, created_at);
CREATE INDEX IF NOT EXISTS ix_chat_messages_tenant ON chat_messages (tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS chat_traces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    session_id UUID REFERENCES chat_sessions (id) ON DELETE SET NULL,
    endpoint VARCHAR(128) NOT NULL,
    intent VARCHAR(64) NOT NULL DEFAULT '',
    status_code SMALLINT NOT NULL DEFAULT 200,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    request_meta JSONB NOT NULL DEFAULT '{}',
    response_meta JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_chat_traces_tenant_created ON chat_traces (tenant_id, created_at DESC);
