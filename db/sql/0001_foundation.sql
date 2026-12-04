-- =====================================================================
-- 0001 — schemas, default privileges, ids, context secret.
-- Runs as edu_owner (migrator connection option role=edu_owner).
-- =====================================================================

-- No function anyone creates is executable by PUBLIC unless granted explicitly.
-- (Each role sets its own defaults; the migrator session can become each of them.)
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
SET LOCAL ROLE edu_security;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
SET LOCAL ROLE edu_audit_writer;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
SET LOCAL ROLE edu_ledger_writer;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
SET LOCAL ROLE edu_owner;

CREATE SCHEMA core;
CREATE SCHEMA audit;

SET LOCAL ROLE edu_security;
CREATE SCHEMA ctx;
CREATE SCHEMA ctx_private;
REVOKE ALL ON SCHEMA ctx_private FROM PUBLIC;

-- UUIDv7 (time-ordered) ids — ADR-0009.
CREATE FUNCTION ctx.uuid_v7() RETURNS uuid
LANGUAGE plpgsql VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
  ts bigint := (extract(epoch FROM clock_timestamp()) * 1000)::bigint;
  b  bytea  := ext.gen_random_bytes(16);
BEGIN
  b := overlay(b PLACING substring(int8send(ts) FROM 3) FROM 1 FOR 6);
  b := set_byte(b, 6, (get_byte(b, 6) & 15) | 112);   -- version 7
  b := set_byte(b, 8, (get_byte(b, 8) & 63) | 128);   -- RFC 4122 variant
  RETURN encode(b, 'hex')::uuid;
END $$;

-- The platform's own tenant (247mobileNG), used for the platform audit chain.
CREATE FUNCTION ctx.platform_tenant_id() RETURNS uuid
LANGUAGE sql IMMUTABLE
SET search_path = pg_catalog
AS $$ SELECT '00000000-0000-7000-8000-000000000000'::uuid $$;

-- HMAC secret for the signed tenant context (ADR-0003). Readable by nobody but edu_security.
CREATE TABLE ctx_private.context_secret (
  id     int   PRIMARY KEY CHECK (id = 1),
  secret bytea NOT NULL CHECK (octet_length(secret) >= 32)
);
INSERT INTO ctx_private.context_secret (id, secret) VALUES (1, ext.gen_random_bytes(32));
REVOKE ALL ON ctx_private.context_secret FROM PUBLIC;

GRANT USAGE ON SCHEMA ctx TO edu_runtime, edu_owner, edu_audit_writer, edu_ledger_writer, edu_platform;
GRANT EXECUTE ON FUNCTION ctx.uuid_v7(), ctx.platform_tenant_id()
  TO edu_runtime, edu_owner, edu_audit_writer, edu_ledger_writer, edu_platform;

SET LOCAL ROLE edu_owner;
GRANT USAGE ON SCHEMA core  TO edu_runtime, edu_security, edu_audit_writer, edu_ledger_writer;
GRANT USAGE ON SCHEMA audit TO edu_runtime, edu_audit_writer;
GRANT CREATE ON SCHEMA audit TO edu_audit_writer;
