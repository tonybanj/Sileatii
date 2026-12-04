-- =====================================================================
-- Sileatii — cluster roles (ADR-0004). Ported from AccrualPlus db/roles/00_roles.sql.
-- Run ONCE per cluster by the infrastructure admin (superuser / rds_superuser),
-- via scripts/bootstrap_db.py. Passwords are set by the bootstrap from the
-- environment / secrets manager, never in this file.
--
-- Rules:
--   * No role is SUPERUSER or BYPASSRLS.
--   * Writer roles (security, audit_writer, ledger_writer) are NOLOGIN and no
--     service role is a member of them: the audit log, the ledger and the
--     context secret are reachable only through their SECURITY DEFINER functions.
--   * Only edu_migrator (deploy/CI) can assume the owning and writer roles.
-- =====================================================================
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT * FROM (VALUES
      ('edu_owner',         false),
      ('edu_security',      false),
      ('edu_audit_writer',  false),
      ('edu_ledger_writer', false),
      ('edu_runtime',       false),
      ('edu_migrator',      true),
      ('edu_app',           true),
      ('edu_worker',        true),
      ('edu_auth',          true),
      ('edu_provisioner',   true),
      ('edu_platform',      true),
      ('edu_reporting_ro',  true)
    ) AS v(name, login)
  LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r.name) THEN
      EXECUTE format(
        'CREATE ROLE %I %s NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION',
        r.name, CASE WHEN r.login THEN 'LOGIN' ELSE 'NOLOGIN' END);
    END IF;
  END LOOP;
END $$;

-- Only the migrator can become the owning / writer roles.
GRANT edu_owner, edu_security, edu_audit_writer, edu_ledger_writer TO edu_migrator;

-- Service roles share the runtime grants. They are NOT members of any owner or writer role.
GRANT edu_runtime TO edu_app, edu_worker, edu_auth, edu_provisioner;

-- Safety nets: runaway queries cannot starve other tenants.
ALTER ROLE edu_app         SET statement_timeout = '30s';
ALTER ROLE edu_app         SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE edu_worker      SET statement_timeout = '5min';
ALTER ROLE edu_auth        SET statement_timeout = '10s';
ALTER ROLE edu_provisioner SET statement_timeout = '5min';
ALTER ROLE edu_platform    SET statement_timeout = '60s';
ALTER ROLE edu_reporting_ro SET statement_timeout = '5min';
ALTER ROLE edu_reporting_ro SET default_transaction_read_only = on;
