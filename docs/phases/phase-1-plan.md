# Phase 1 Plan — Platform foundations

**Approval of Phase 0:** given by the product owner on 2026-12-04 ("keep going"). The defaults in `OPEN_QUESTIONS.md` stand until answered otherwise.

**Goal:** a running Django platform where schools (tenants) are isolated by the database itself. Every request carries a signed tenant context, every write is audited in a hash chain, and a first Super Admin console can create and manage tenants. No school features yet.

## Steps

| Step | Scope | Exit check |
|---|---|---|
| **1. Secure core** ✅ done 2026-12-04 | Django project skeleton; UBI 9 Containerfile + compose; CI with security scanners; DB roles; signed tenant context; RLS templates; hash-chained audit; outbox; numbering; tenancy middleware; role-specific DB aliases; scoped managers | Context forgery tests, cross-tenant leakage suite (all tenant tables), audit tamper tests, role privilege tests all pass in CI |
| **2. Identity** | Login (Argon2id), sessions minted by `edu_auth`, **OIDC provider for AdhereHR SSO (ADR-0024)**, TOTP + WebAuthn MFA, step-up, lockout (django-axes-equivalent on our session table), OTP invitations (AdhereHR pattern), password reset, org SSO (OIDC) skeleton | Auth tests, lockout tests, MFA-required paths refuse with LT005 |
| **3. Access** | Roles and permissions catalogue (`docs/permissions.yaml`), custom roles, relationship-rule framework, generated permission-matrix tests, break-glass | Matrix suite passes (allowed and forbidden) |
| **4. Super Admin v1** | Separate `admin.` plane: tenant provisioning wizard (including AdhereHR org provisioning), plans and feature flags, trial lifecycle (AdhereHR), suspend/grace/reactivate, support grants, platform audit chain, first KPI cards (P01–P04, P08, P09) with ECharts | Provisioning E2E; platform role cannot read tenant tables |
| **5. Ops baseline** | Celery + outbox relay, notifications service (email via SES adapter, SMS adapter interface), structured logging, OpenTelemetry, health endpoints, seed command for "Greenfield Mixed Boarding College", `docs/runbooks/aws-cutover.md` | Outbox at-least-once + idempotency tests; seed runs clean |

## Step 1 detail

**Files**
- `pyproject.toml`, `requirements/{base,dev}.txt`, `manage.py`, `config/settings/{base,dev,test,prod}.py`, `config/urls.py`, `config/db_routers.py`
- `apps/core/` (ids, tenancy context, scoped manager, outbox, numbering, DB errors)
- `apps/tenancy/` (tenant, school, membership models; middleware)
- `apps/identity/` (user, session, api key models; minimal for context entry)
- `apps/audit/` (audit service, verify)
- `db/roles/00_roles.sql`, `scripts/bootstrap_db.py`
- SQL in Django migrations: `ctx` schema (signed context), RLS policies, `audit` schema
- `Containerfile`, `compose.yaml`, `.env.example`, `.github/workflows/ci.yml`
- `tests/` (context, leakage, audit, roles, middleware)

**Migrations:** `core.0001` (extensions check, schemas, uuid_v7, ctx functions); `identity.0001`; `tenancy.0001`; `audit.0001`; `core.0002` (outbox, numbering); RLS migrations per app.

**Risks:** Django expects one DB user. Mitigation: role-specific aliases and a router that allows migrations only on `migrator`. Django test runner wants to flush tables, which the runtime role can't do. Mitigation: tests create their own tenants and never flush.

**Out of scope for Step 1:** login UI, MFA, Celery, any school feature.
