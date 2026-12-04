-- =====================================================================
-- 0002 — core tables: tenants, identity, schools, outbox, numbering.
-- Owner: edu_owner. Every tenant-owned table carries tenant_id and a
-- UNIQUE (tenant_id, id) so children can use composite same-tenant FKs.
-- =====================================================================

SET LOCAL ROLE edu_owner;

CREATE TABLE core.tenants (
  id             uuid        PRIMARY KEY DEFAULT ctx.uuid_v7(),
  slug           ext.citext  NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]([a-z0-9-]{1,38}[a-z0-9])$'),
  name           text        NOT NULL,
  kind           text        NOT NULL CHECK (kind IN ('platform', 'school_group')),
  status         text        NOT NULL DEFAULT 'provisioning'
                             CHECK (status IN ('provisioning','trial','active','grace','suspended','offboarded')),
  isolation_tier text        NOT NULL DEFAULT 'shared' CHECK (isolation_tier IN ('shared','dedicated','onprem')),
  data_region    text        NOT NULL DEFAULT 'default',
  trial_ends_on  date,
  created_at     timestamptz NOT NULL DEFAULT now()
);
-- The platform tenant exists from the start (inserted before RLS is enabled).
INSERT INTO core.tenants (id, slug, name, kind, status)
VALUES (ctx.platform_tenant_id(), 'platform', '247mobileNG Platform', 'platform', 'active');

CREATE TABLE core.users (
  id                uuid        PRIMARY KEY DEFAULT ctx.uuid_v7(),
  email             ext.citext  UNIQUE,
  phone_e164        text        UNIQUE CHECK (phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
  full_name         text        NOT NULL,
  password_hash     text,
  status            text        NOT NULL DEFAULT 'invited' CHECK (status IN ('invited','active','locked','disabled')),
  is_platform_staff boolean     NOT NULL DEFAULT false,
  created_at        timestamptz NOT NULL DEFAULT now(),
  CHECK (email IS NOT NULL OR phone_e164 IS NOT NULL)
);

CREATE TABLE core.sessions (
  id              uuid        PRIMARY KEY DEFAULT ctx.uuid_v7(),
  user_id         uuid        NOT NULL REFERENCES core.users(id),
  token_hash      bytea       NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
  stage           text        NOT NULL CHECK (stage IN ('pending_mfa','active')),
  created_at      timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL,
  idle_expires_at timestamptz,
  revoked_at      timestamptz,
  ip              inet,
  user_agent      text
);
CREATE INDEX sessions_user_idx ON core.sessions (user_id);

CREATE TABLE core.memberships (
  id         uuid        NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id  uuid        NOT NULL REFERENCES core.tenants(id),
  user_id    uuid        NOT NULL REFERENCES core.users(id),
  kind       text        NOT NULL CHECK (kind IN ('staff','parent','student','alumni')),
  status     text        NOT NULL DEFAULT 'invited' CHECK (status IN ('invited','active','suspended','ended')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, user_id, kind)
);
CREATE INDEX memberships_user_idx ON core.memberships (user_id);

CREATE TABLE core.api_keys (
  id         uuid        NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id  uuid        NOT NULL REFERENCES core.tenants(id),
  name       text        NOT NULL,
  key_hash   bytea       NOT NULL UNIQUE CHECK (octet_length(key_hash) = 32),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz,
  revoked_at timestamptz,
  UNIQUE (tenant_id, id)
);

CREATE TABLE core.schools (
  id          uuid        NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id   uuid        NOT NULL REFERENCES core.tenants(id),
  name        text        NOT NULL,
  school_type text        NOT NULL CHECK (school_type IN ('day','boarding','mixed')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id)
);

CREATE TABLE core.campuses (
  id         uuid        NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id  uuid        NOT NULL,
  school_id  uuid        NOT NULL,
  name       text        NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  -- Composite same-tenant FK: a campus can never point at another tenant's school.
  FOREIGN KEY (tenant_id, school_id) REFERENCES core.schools (tenant_id, id)
);

CREATE TABLE core.numbering_series (
  id         uuid    NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id  uuid    NOT NULL REFERENCES core.tenants(id),
  key        text    NOT NULL CHECK (key ~ '^[a-z][a-z0-9_.:/-]*$'),
  prefix     text    NOT NULL DEFAULT '',
  pad        int     NOT NULL DEFAULT 5 CHECK (pad BETWEEN 1 AND 12),
  next_value bigint  NOT NULL DEFAULT 1 CHECK (next_value >= 1),
  gap_free   boolean NOT NULL DEFAULT false,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, key)
);

-- Transactional outbox (ADR-0008). Every side effect is a row here, written in the
-- same transaction as the business change, dispatched by a worker.
CREATE TABLE core.outbox (
  id            uuid        NOT NULL DEFAULT ctx.uuid_v7() PRIMARY KEY,
  tenant_id     uuid        NOT NULL REFERENCES core.tenants(id),
  topic         text        NOT NULL CHECK (topic ~ '^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$'),
  payload       jsonb       NOT NULL,
  status        text        NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','dispatched','failed')),
  attempts      int         NOT NULL DEFAULT 0,
  available_at  timestamptz NOT NULL DEFAULT now(),
  created_at    timestamptz NOT NULL DEFAULT now(),
  dispatched_at timestamptz,
  last_error    text,
  UNIQUE (tenant_id, id)
);
CREATE INDEX outbox_pending_idx ON core.outbox (available_at) WHERE status = 'pending';

-- Grants (column lists keep secrets out of the runtime roles' reach).
GRANT SELECT ON core.tenants TO edu_runtime;
GRANT SELECT (id, email, phone_e164, full_name, status, is_platform_staff, created_at) ON core.users TO edu_runtime;
GRANT SELECT (id, user_id, stage, created_at, expires_at, idle_expires_at, revoked_at) ON core.sessions TO edu_runtime;
GRANT SELECT, INSERT, UPDATE ON core.memberships TO edu_runtime;
GRANT SELECT (id, tenant_id, name, created_at, expires_at, revoked_at) ON core.api_keys TO edu_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON core.schools, core.campuses TO edu_runtime;
GRANT SELECT, INSERT, UPDATE ON core.numbering_series TO edu_runtime;
GRANT SELECT, INSERT, UPDATE ON core.outbox TO edu_runtime;

GRANT SELECT ON core.tenants, core.users, core.sessions, core.memberships, core.api_keys TO edu_security;
