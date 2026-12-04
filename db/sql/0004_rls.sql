-- =====================================================================
-- 0004 — Row-level security (ADR-0002; ported from AccrualPlus 04_rls).
-- RLS is ENABLED and FORCED on every table holding tenant or user data,
-- so even the owning role is filtered. Policies read the context through
-- ctx.*() wrapped in a scalar subquery, so the signature check runs once
-- per statement (InitPlan), not once per row.
--
-- Templates:
--   T  strict tenant   tenant_id = (SELECT ctx.require_tenant_id())
--   U  user-owned      user_id   = (SELECT ctx.current_user_id())
-- =====================================================================
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['tenants','users','sessions','memberships','api_keys',
                           'schools','campuses','numbering_series','outbox']
  LOOP
    EXECUTE format('ALTER TABLE core.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE core.%I FORCE ROW LEVEL SECURITY', t);
  END LOOP;

SET LOCAL ROLE edu_owner;

  -- Template T: strict tenant tables.
  FOREACH t IN ARRAY ARRAY['memberships','api_keys','schools','campuses','numbering_series','outbox']
  LOOP
    EXECUTE format($p$
      CREATE POLICY tenant_isolation ON core.%I TO edu_runtime
        USING      (tenant_id = (SELECT ctx.require_tenant_id()))
        WITH CHECK (tenant_id = (SELECT ctx.require_tenant_id()))$p$, t);
  END LOOP;

  -- The security role (owner of ctx.* functions) reads identity tables to validate credentials.
  FOREACH t IN ARRAY ARRAY['tenants','users','sessions','memberships','api_keys']
  LOOP
    EXECUTE format('CREATE POLICY security_read ON core.%I FOR SELECT TO edu_security USING (true)', t);
  END LOOP;
END $$;

-- tenants: a request sees only its own tenant row.
CREATE POLICY tenant_self ON core.tenants FOR SELECT TO edu_runtime
  USING (id = (SELECT ctx.require_tenant_id()));

-- users: yourself, plus members of the tenant you are in.
CREATE POLICY user_visible ON core.users FOR SELECT TO edu_runtime
  USING (id = (SELECT ctx.current_user_id())
         OR EXISTS (SELECT 1 FROM core.memberships m
                     WHERE m.user_id = users.id
                       AND m.tenant_id = (SELECT ctx.current_tenant_id())));

-- sessions: your own only.
CREATE POLICY session_own ON core.sessions FOR SELECT TO edu_runtime
  USING (user_id = (SELECT ctx.current_user_id()));
