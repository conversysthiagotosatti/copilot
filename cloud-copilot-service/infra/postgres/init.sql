-- RLS by connection-scoped tenant: SELECT set_config('app.tenant_id', '<tenant-uuid>', true);
-- Applies only when corresponding tables exist (safe for fresh init volumes).

CREATE SCHEMA IF NOT EXISTS app;

CREATE OR REPLACE FUNCTION app._effective_tenant() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(trim(COALESCE(current_setting('app.tenant_id', true), '')), '')::uuid;
$$;

DO $$
BEGIN
  IF to_regclass('public.tenant_configs') IS NOT NULL THEN
    EXECUTE 'ALTER TABLE tenant_configs ENABLE ROW LEVEL SECURITY';
    EXECUTE 'ALTER TABLE tenant_configs FORCE ROW LEVEL SECURITY';
    EXECUTE 'DROP POLICY IF EXISTS tenant_configs_tenant_rw ON tenant_configs';
    EXECUTE $p$
      CREATE POLICY tenant_configs_tenant_rw ON tenant_configs
        USING (tenant_id = app._effective_tenant())
        WITH CHECK (tenant_id = app._effective_tenant())
    $p$;
  END IF;

  IF to_regclass('public.chat_sessions') IS NOT NULL THEN
    EXECUTE 'ALTER TABLE chat_sessions ENABLE ROW LEVEL SECURITY';
    EXECUTE 'ALTER TABLE chat_sessions FORCE ROW LEVEL SECURITY';
    EXECUTE 'DROP POLICY IF EXISTS chat_sessions_tenant_rw ON chat_sessions';
    EXECUTE $p$
      CREATE POLICY chat_sessions_tenant_rw ON chat_sessions
        USING (tenant_id = app._effective_tenant())
        WITH CHECK (tenant_id = app._effective_tenant())
    $p$;
  END IF;

  IF to_regclass('public.audit_logs') IS NOT NULL THEN
    EXECUTE 'ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY';
    EXECUTE 'ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY';
    EXECUTE 'DROP POLICY IF EXISTS audit_logs_tenant_rw ON audit_logs';
    EXECUTE $p$
      CREATE POLICY audit_logs_tenant_rw ON audit_logs
        USING (tenant_id = app._effective_tenant())
        WITH CHECK (tenant_id = app._effective_tenant())
    $p$;
  END IF;

  IF to_regclass('public.token_usage') IS NOT NULL THEN
    EXECUTE 'ALTER TABLE token_usage ENABLE ROW LEVEL SECURITY';
    EXECUTE 'ALTER TABLE token_usage FORCE ROW LEVEL SECURITY';
    EXECUTE 'DROP POLICY IF EXISTS token_usage_tenant_rw ON token_usage';
    EXECUTE $p$
      CREATE POLICY token_usage_tenant_rw ON token_usage
        USING (tenant_id = app._effective_tenant())
        WITH CHECK (tenant_id = app._effective_tenant())
    $p$;
  END IF;
END$$;
