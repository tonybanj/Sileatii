-- =====================================================================
-- 0003 — Signed tenant context (ADR-0003; ported from AccrualPlus
-- 20261008090200_tenant_context.sql / ADR-0008).
--
-- Every transaction that touches tenant data starts with exactly one of:
--   ctx.enter_user(session_token)              user-scoped, no tenant
--   ctx.enter_tenant(session_token, tenant)    interactive request
--   ctx.enter_api_key(api_key)                 API-key request
--   ctx.enter_system(tenant, reason)           edu_worker / edu_provisioner only
--
-- Each validates access against live rows, then SET LOCALs the app.* settings
-- plus an HMAC over (settings, backend pid, transaction start). RLS policies
-- read the context ONLY through ctx.current_*(), which re-verify the HMAC.
-- A raw set_config('app.tenant_id', ...) (e.g. via SQL injection) therefore
-- fails with LT002, and the context dies with the transaction.
--
-- Error codes: LT001 no context · LT002 bad signature · LT003 access denied ·
-- LT004 invalid credential · LT005 MFA required · LT006 tenant not active ·
-- LT007 system context not allowed for this role.
-- Owner: edu_security.
-- =====================================================================
SET LOCAL ROLE edu_security;

CREATE FUNCTION ctx._payload() RETURNS text
LANGUAGE sql STABLE
SET search_path = pg_catalog
AS $$
  SELECT concat_ws('|',
    coalesce(current_setting('app.tenant_id',  true), ''),
    coalesce(current_setting('app.user_id',    true), ''),
    coalesce(current_setting('app.session_id', true), ''),
    coalesce(current_setting('app.api_key_id', true), ''),
    coalesce(current_setting('app.actor_kind', true), ''),
    pg_backend_pid()::text,
    extract(epoch FROM transaction_timestamp())::text)
$$;

CREATE FUNCTION ctx._sign(p text) RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE v bytea;
BEGIN
  SELECT secret INTO v FROM ctx_private.context_secret WHERE id = 1;
  RETURN encode(ext.hmac(convert_to(p, 'UTF8'), v, 'sha256'), 'hex');
END $$;

CREATE FUNCTION ctx._set_context(p_tenant uuid, p_user uuid, p_session uuid, p_api_key uuid, p_kind text)
RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
BEGIN
  IF p_kind NOT IN ('user', 'api_key', 'system') THEN
    RAISE EXCEPTION 'invalid actor kind' USING ERRCODE = 'LT002';
  END IF;
  -- is_local = true: everything vanishes at COMMIT/ROLLBACK, so a pooled
  -- connection can never carry one request's tenant into the next.
  PERFORM set_config('app.tenant_id',  coalesce(p_tenant::text,  ''), true);
  PERFORM set_config('app.user_id',    coalesce(p_user::text,    ''), true);
  PERFORM set_config('app.session_id', coalesce(p_session::text, ''), true);
  PERFORM set_config('app.api_key_id', coalesce(p_api_key::text, ''), true);
  PERFORM set_config('app.actor_kind', p_kind, true);
  PERFORM set_config('app.ctx_sig', ctx._sign(ctx._payload()), true);
END $$;

-- true = valid signed context; false = no context; raises LT002 on a bad signature.
CREATE FUNCTION ctx._valid() RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE v_sig text := nullif(current_setting('app.ctx_sig', true), '');
BEGIN
  IF v_sig IS NULL THEN
    -- Settings present without a signature = forged.
    IF coalesce(current_setting('app.tenant_id', true), '') <> ''
       OR coalesce(current_setting('app.user_id', true), '') <> '' THEN
      RAISE EXCEPTION 'tenant context signature invalid' USING ERRCODE = 'LT002';
    END IF;
    RETURN false;
  END IF;
  IF v_sig IS DISTINCT FROM ctx._sign(ctx._payload()) THEN
    RAISE EXCEPTION 'tenant context signature invalid' USING ERRCODE = 'LT002';
  END IF;
  RETURN true;
END $$;

CREATE FUNCTION ctx._guc_uuid(p_name text) RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
BEGIN
  IF NOT ctx._valid() THEN RETURN NULL; END IF;
  RETURN nullif(current_setting(p_name, true), '')::uuid;
END $$;

-- ---------- verified readers (used by policies, triggers, writer functions) ----------
CREATE FUNCTION ctx.current_tenant_id()  RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$ SELECT ctx._guc_uuid('app.tenant_id') $$;
CREATE FUNCTION ctx.current_user_id()    RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$ SELECT ctx._guc_uuid('app.user_id') $$;
CREATE FUNCTION ctx.current_session_id() RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$ SELECT ctx._guc_uuid('app.session_id') $$;
CREATE FUNCTION ctx.current_api_key_id() RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$ SELECT ctx._guc_uuid('app.api_key_id') $$;

CREATE FUNCTION ctx.current_actor_kind() RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$
BEGIN
  IF NOT ctx._valid() THEN RETURN 'anonymous'; END IF;
  RETURN coalesce(nullif(current_setting('app.actor_kind', true), ''), 'anonymous');
END $$;

-- Fail-closed: no context => error, never "empty result", so a missing
-- context is a loud bug, not a silent one.
CREATE FUNCTION ctx.require_tenant_id() RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog
AS $$
DECLARE v uuid := ctx.current_tenant_id();
BEGIN
  IF v IS NULL THEN
    RAISE EXCEPTION 'no tenant context' USING ERRCODE = 'LT001';
  END IF;
  RETURN v;
END $$;

-- ---------- credential lookups ----------
CREATE FUNCTION ctx._session_by_token(p_token text,
  OUT session_id uuid, OUT user_id uuid, OUT stage text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
BEGIN
  SELECT s.id, s.user_id, s.stage INTO session_id, user_id, stage
    FROM core.sessions s
    JOIN core.users u ON u.id = s.user_id
   WHERE s.token_hash = ext.digest(convert_to(p_token, 'UTF8'), 'sha256')
     AND s.revoked_at IS NULL
     AND s.expires_at > now()
     AND (s.idle_expires_at IS NULL OR s.idle_expires_at > now())
     AND u.status = 'active';
  IF session_id IS NULL THEN
    RAISE EXCEPTION 'session invalid' USING ERRCODE = 'LT004';
  END IF;
END $$;

-- ---------- entry points ----------
CREATE FUNCTION ctx.enter_user(p_session_token text) RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE s record;
BEGIN
  s := ctx._session_by_token(p_session_token);
  PERFORM ctx._set_context(NULL, s.user_id, s.session_id, NULL, 'user');
  RETURN s.user_id;
END $$;

-- Access is re-validated against live rows on every request, so revoking a
-- membership or suspending a tenant takes effect on the next request.
CREATE FUNCTION ctx.enter_tenant(p_session_token text, p_tenant uuid, OUT user_id uuid, OUT kinds text[])
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
  s        record;
  v_status text;
BEGIN
  s := ctx._session_by_token(p_session_token);
  IF s.stage <> 'active' THEN
    RAISE EXCEPTION 'mfa required' USING ERRCODE = 'LT005';
  END IF;
  user_id := s.user_id;

  SELECT array_agg(m.kind ORDER BY m.kind) INTO kinds
    FROM core.memberships m
   WHERE m.tenant_id = p_tenant AND m.user_id = s.user_id AND m.status = 'active';

  -- Same error for "does not exist" and "no access": no existence oracle.
  IF kinds IS NULL THEN
    RAISE EXCEPTION 'access denied' USING ERRCODE = 'LT003';
  END IF;

  SELECT t.status INTO v_status FROM core.tenants t WHERE t.id = p_tenant;
  -- Only someone who passed the access check learns the tenant is not active.
  IF v_status NOT IN ('trial', 'active', 'grace') THEN
    RAISE EXCEPTION 'tenant not active' USING ERRCODE = 'LT006';
  END IF;

  PERFORM ctx._set_context(p_tenant, s.user_id, s.session_id, NULL, 'user');
END $$;

CREATE FUNCTION ctx.enter_api_key(p_key text, OUT tenant_id uuid, OUT api_key_id uuid)
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
BEGIN
  SELECT k.tenant_id, k.id INTO tenant_id, api_key_id
    FROM core.api_keys k
    JOIN core.tenants t ON t.id = k.tenant_id AND t.status IN ('trial', 'active', 'grace')
   WHERE k.key_hash = ext.digest(convert_to(p_key, 'UTF8'), 'sha256')
     AND k.revoked_at IS NULL
     AND (k.expires_at IS NULL OR k.expires_at > now());
  IF api_key_id IS NULL THEN
    RAISE EXCEPTION 'api key invalid' USING ERRCODE = 'LT004';
  END IF;
  PERFORM ctx._set_context(tenant_id, NULL, NULL, api_key_id, 'api_key');
END $$;

-- Background jobs and provisioning. Only the worker and provisioner login
-- roles may call it: session_user is the login role even inside SECURITY DEFINER.
CREATE FUNCTION ctx.enter_system(p_tenant uuid, p_reason text) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE v_status text;
BEGIN
  IF session_user NOT IN ('edu_worker', 'edu_provisioner') THEN
    RAISE EXCEPTION 'system context not allowed for %', session_user USING ERRCODE = 'LT007';
  END IF;
  IF p_reason IS NULL OR length(trim(p_reason)) < 3 THEN
    RAISE EXCEPTION 'system context needs a reason' USING ERRCODE = 'LT007';
  END IF;
  SELECT t.status INTO v_status FROM core.tenants t WHERE t.id = p_tenant;
  IF v_status IS NULL OR v_status = 'offboarded' THEN
    RAISE EXCEPTION 'access denied' USING ERRCODE = 'LT003';
  END IF;
  PERFORM ctx._set_context(p_tenant, NULL, NULL, NULL, 'system');
  PERFORM set_config('app.system_reason', p_reason, true);
END $$;

-- Host routing: subdomain -> tenant id. Reveals only that a slug exists,
-- which the public subdomain already does.
CREATE FUNCTION ctx.resolve_tenant(p_slug text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
  SELECT t.id FROM core.tenants t
   WHERE t.slug = p_slug::ext.citext AND t.kind = 'school_group' AND t.status <> 'offboarded'
$$;

-- ---------- grants ----------
-- Private helpers: owner only (default privileges already removed PUBLIC).
GRANT EXECUTE ON FUNCTION
  ctx.current_tenant_id(), ctx.current_user_id(), ctx.current_session_id(),
  ctx.current_api_key_id(), ctx.current_actor_kind(), ctx.require_tenant_id()
  TO edu_runtime, edu_audit_writer, edu_ledger_writer, edu_owner;
GRANT EXECUTE ON FUNCTION
  ctx.enter_user(text), ctx.enter_tenant(text, uuid), ctx.enter_api_key(text),
  ctx.enter_system(uuid, text), ctx.resolve_tenant(text)
  TO edu_runtime;

SET LOCAL ROLE edu_owner;
