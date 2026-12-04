-- =====================================================================
-- 0005 — Hash-chained audit log (ADR-0006; ported from AccrualPlus
-- 20261008090500_audit_log.sql / ADR-0004).
--
-- One chain per tenant. audit.append() is SECURITY DEFINER, owned by the
-- NOLOGIN role edu_audit_writer, locks the tenant's chain head, and computes
--   hash = sha256(prev_hash || canonical_v1(row)).
-- Actor fields come ONLY from the signed context, never from parameters.
-- No runtime role can INSERT/UPDATE/DELETE the log; triggers block everyone
-- (including the owner) from UPDATE/DELETE/TRUNCATE. A superuser who disables
-- the triggers and edits a row is caught by audit.verify_chain().
-- Error codes: LT020 append-only violation · LT003 tenant mismatch.
-- =====================================================================

SET LOCAL ROLE edu_owner;

CREATE TABLE audit.chain_heads (
  tenant_id  uuid        PRIMARY KEY REFERENCES core.tenants(id),
  last_seq   bigint      NOT NULL DEFAULT 0,
  last_hash  bytea       NOT NULL DEFAULT '\x0000000000000000000000000000000000000000000000000000000000000000'::bytea,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE audit.audit_log (
  tenant_id            uuid        NOT NULL REFERENCES core.tenants(id),
  seq                  bigint      NOT NULL CHECK (seq >= 1),
  id                   uuid        NOT NULL DEFAULT ctx.uuid_v7() UNIQUE,
  occurred_at          timestamptz NOT NULL,
  request_id           text,
  actor_kind           text        NOT NULL CHECK (actor_kind IN ('user','api_key','system','anonymous','platform_staff')),
  actor_user_id        uuid,
  actor_api_key_id     uuid,
  impersonator_user_id uuid,
  action               text        NOT NULL CHECK (action ~ '^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){2,}$'),
  resource_type        text,
  resource_id          text,
  before               jsonb,
  after                jsonb,
  ip                   inet,
  user_agent           text,
  device_id            text,
  metadata             jsonb       NOT NULL DEFAULT '{}'::jsonb,
  hash_version         smallint    NOT NULL DEFAULT 1,
  prev_hash            bytea       NOT NULL CHECK (octet_length(prev_hash) = 32),
  hash                 bytea       NOT NULL CHECK (octet_length(hash) = 32),
  PRIMARY KEY (tenant_id, seq)
);
CREATE INDEX audit_log_resource_idx ON audit.audit_log (tenant_id, resource_type, resource_id);
CREATE INDEX audit_log_time_idx     ON audit.audit_log (tenant_id, occurred_at);
CREATE INDEX audit_log_actor_idx    ON audit.audit_log (tenant_id, actor_user_id, occurred_at);

-- Daily anchors of chain heads to WORM storage (S3 Object Lock / MinIO lock).
CREATE TABLE audit.chain_checkpoints (
  tenant_id   uuid        NOT NULL REFERENCES core.tenants(id),
  seq         bigint      NOT NULL,
  hash        bytea       NOT NULL,
  anchored_at timestamptz NOT NULL DEFAULT now(),
  anchor_ref  text        NOT NULL,
  PRIMARY KEY (tenant_id, seq)
);

CREATE FUNCTION audit.tg_immutable() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  RAISE EXCEPTION 'audit log is append-only (% blocked)', TG_OP USING ERRCODE = 'LT020';
END $$;

CREATE TRIGGER immutable_rows     BEFORE UPDATE OR DELETE ON audit.audit_log
  FOR EACH ROW EXECUTE FUNCTION audit.tg_immutable();
CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON audit.audit_log
  FOR EACH STATEMENT EXECUTE FUNCTION audit.tg_immutable();
CREATE TRIGGER immutable_rows     BEFORE UPDATE OR DELETE ON audit.chain_checkpoints
  FOR EACH ROW EXECUTE FUNCTION audit.tg_immutable();

-- Canonical form v1: jsonb text of a fixed key set, UTC timestamps to the microsecond.
CREATE FUNCTION audit.canonical_v1(r audit.audit_log) RETURNS bytea
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
  SELECT convert_to(jsonb_build_object(
    'v',                    1,
    'tenant_id',            r.tenant_id,
    'seq',                  r.seq,
    'id',                   r.id,
    'occurred_at',          to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    'request_id',           r.request_id,
    'actor_kind',           r.actor_kind,
    'actor_user_id',        r.actor_user_id,
    'actor_api_key_id',     r.actor_api_key_id,
    'impersonator_user_id', r.impersonator_user_id,
    'action',               r.action,
    'resource_type',        r.resource_type,
    'resource_id',          r.resource_id,
    'before',               r.before,
    'after',                r.after,
    'ip',                   host(r.ip),
    'user_agent',           r.user_agent,
    'device_id',            r.device_id,
    'metadata',             r.metadata
  )::text, 'UTF8')
$$;

ALTER TABLE audit.audit_log         ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit.audit_log         FORCE  ROW LEVEL SECURITY;
ALTER TABLE audit.chain_heads       ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit.chain_heads       FORCE  ROW LEVEL SECURITY;
ALTER TABLE audit.chain_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit.chain_checkpoints FORCE  ROW LEVEL SECURITY;

CREATE POLICY tenant_read ON audit.audit_log FOR SELECT TO edu_runtime
  USING (tenant_id = (SELECT ctx.require_tenant_id()));
CREATE POLICY tenant_read ON audit.chain_checkpoints FOR SELECT TO edu_runtime
  USING (tenant_id = (SELECT ctx.require_tenant_id()));
CREATE POLICY writer_all ON audit.audit_log         TO edu_audit_writer USING (true) WITH CHECK (true);
CREATE POLICY writer_all ON audit.chain_heads       TO edu_audit_writer USING (true) WITH CHECK (true);
CREATE POLICY writer_all ON audit.chain_checkpoints TO edu_audit_writer USING (true) WITH CHECK (true);

GRANT SELECT ON audit.audit_log, audit.chain_checkpoints TO edu_runtime;
GRANT SELECT, INSERT ON audit.audit_log, audit.chain_checkpoints TO edu_audit_writer;
GRANT SELECT, INSERT, UPDATE ON audit.chain_heads TO edu_audit_writer;
GRANT EXECUTE ON FUNCTION audit.canonical_v1(audit.audit_log) TO edu_audit_writer;

SET LOCAL ROLE edu_audit_writer;

CREATE FUNCTION audit.append(
  p_tenant        uuid,
  p_action        text,
  p_resource_type text  DEFAULT NULL,
  p_resource_id   text  DEFAULT NULL,
  p_before        jsonb DEFAULT NULL,
  p_after         jsonb DEFAULT NULL,
  p_request_id    text  DEFAULT NULL,
  p_ip            inet  DEFAULT NULL,
  p_user_agent    text  DEFAULT NULL,
  p_device_id     text  DEFAULT NULL,
  p_metadata      jsonb DEFAULT '{}'::jsonb)
RETURNS bigint
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
  v_cur  uuid := ctx.require_tenant_id();
  v_head audit.chain_heads;
  r      audit.audit_log;
BEGIN
  -- A tenant writes only to its own chain. The platform chain is written by
  -- the platform plane (Phase 1 Step 4), never from a tenant context.
  IF p_tenant IS DISTINCT FROM v_cur THEN
    RAISE EXCEPTION 'audit tenant must match context' USING ERRCODE = 'LT003';
  END IF;

  INSERT INTO audit.chain_heads (tenant_id) VALUES (p_tenant) ON CONFLICT DO NOTHING;
  SELECT * INTO v_head FROM audit.chain_heads WHERE tenant_id = p_tenant FOR UPDATE;

  r.tenant_id        := p_tenant;
  r.seq              := v_head.last_seq + 1;
  r.id               := ctx.uuid_v7();
  r.occurred_at      := date_trunc('microseconds', clock_timestamp());
  r.request_id       := p_request_id;
  r.actor_kind       := ctx.current_actor_kind();
  r.actor_user_id    := ctx.current_user_id();
  r.actor_api_key_id := ctx.current_api_key_id();
  r.action           := p_action;
  r.resource_type    := p_resource_type;
  r.resource_id      := p_resource_id;
  r.before           := p_before;
  r.after            := p_after;
  r.ip               := p_ip;
  r.user_agent       := p_user_agent;
  r.device_id        := p_device_id;
  r.metadata         := coalesce(p_metadata, '{}'::jsonb);
  r.hash_version     := 1;
  r.prev_hash        := v_head.last_hash;
  r.hash             := ext.digest(r.prev_hash || audit.canonical_v1(r), 'sha256');

  INSERT INTO audit.audit_log VALUES (r.*);
  UPDATE audit.chain_heads
     SET last_seq = r.seq, last_hash = r.hash, updated_at = now()
   WHERE tenant_id = p_tenant;
  RETURN r.seq;
END $$;

-- Recompute the current tenant's chain. ok = false and first_bad_seq set on the
-- first row whose link, hash or sequence does not verify, or if the head disagrees.
CREATE FUNCTION audit.verify_chain(p_tenant uuid,
  OUT ok boolean, OUT checked bigint, OUT first_bad_seq bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
  r      audit.audit_log;
  v_prev bytea  := '\x0000000000000000000000000000000000000000000000000000000000000000'::bytea;
  v_seq  bigint := 0;
  v_head audit.chain_heads;
BEGIN
  IF p_tenant IS DISTINCT FROM ctx.require_tenant_id() THEN
    RAISE EXCEPTION 'audit tenant must match context' USING ERRCODE = 'LT003';
  END IF;
  ok := true; checked := 0;
  FOR r IN SELECT * FROM audit.audit_log WHERE tenant_id = p_tenant ORDER BY seq LOOP
    v_seq := v_seq + 1;
    IF r.seq <> v_seq
       OR r.prev_hash <> v_prev
       OR r.hash <> ext.digest(r.prev_hash || audit.canonical_v1(r), 'sha256') THEN
      ok := false; first_bad_seq := r.seq; RETURN;
    END IF;
    v_prev := r.hash;
    checked := checked + 1;
  END LOOP;
  SELECT * INTO v_head FROM audit.chain_heads WHERE tenant_id = p_tenant;
  IF coalesce(v_head.last_seq, 0) <> v_seq OR coalesce(v_head.last_hash, v_prev) <> v_prev THEN
    ok := false; first_bad_seq := v_seq + 1;
  END IF;
END $$;

GRANT EXECUTE ON FUNCTION
  audit.append(uuid, text, text, text, jsonb, jsonb, text, inet, text, text, jsonb),
  audit.verify_chain(uuid)
  TO edu_runtime;

SET LOCAL ROLE edu_owner;
