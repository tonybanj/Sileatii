# Architecture Decision Records

Status key: **Proposed** (awaiting owner approval) · **Accepted** · **Superseded**.
Every ADR here is **Proposed** until the product owner approves Phase 0.

Where a decision is inherited from AccrualPlus or AdhereHR, the source is cited. Those designs were tested on PostgreSQL 16; we are porting their *invariants and tests*, not their TypeScript.

| # | Title | Status |
|---|---|---|
| 0001 | Django modular monolith | Proposed |
| 0002 | Shared schema + RLS by default; dedicated DB and on-prem as premium tiers | Proposed |
| 0003 | HMAC-signed, transaction-local tenant context | Proposed |
| 0004 | Database role model, including NOLOGIN writer roles | Proposed |
| 0005 | Money as NUMERIC(20,6) + ISO-4217; accounting dates as DATE | Proposed |
| 0006 | Per-tenant SHA-256 hash-chained audit log, anchored to WORM storage | Proposed |
| 0007 | Ledger posting through database functions (ported from AccrualPlus) | Proposed |
| 0008 | Transactional outbox for all side effects | Proposed |
| 0009 | Identifiers: UUIDv7 primary keys, human numbers per series | Proposed |
| 0010 | Web UI: server-rendered Django + HTMX + Alpine + Tailwind | Proposed |
| 0011 | Native mobile apps on the DRF API | Proposed |
| 0012 | Offline sync by event log and server reconciliation | Proposed |
| 0013 | Charts: Apache ECharts fed by a governed metrics layer | Proposed |
| 0014 | Analytics on a separate schema, never on posting tables | Proposed |
| 0015 | Platform (Super Admin) plane separated from tenant plane | Proposed |
| 0016 | Build in the cloud dev workspace now, deploy to AWS later | Proposed |
| 0017 | Production OS: RHEL 9 + rootless Podman + SELinux enforcing | Proposed |
| 0018 | Hosting target on AWS (decision deferred, criteria fixed) | Proposed — deferred |
| 0019 | Field-level encryption with per-tenant envelope keys | Proposed |
| 0020 | Authorisation: RBAC + relationship-based rules (django-rules) | Proposed |
| 0021 | Vendors, procurement and inventory adopted from AdhereHR | Accepted (owner, 2026-12-04) |
| 0022 | Four-way messaging: SMS, WhatsApp, email, then phone call | Accepted (owner, 2026-12-04) |
| 0024 | Adopt full AdhereHR by integration, not porting | Accepted (owner, 2026-12-04); supersedes the porting approach in ADR-0021 |
| 0023 | One code service for gate passes, pickup and reunification (AdhereHR gate-pass pattern) | Accepted (owner, 2026-12-04); port pending |

---

## ADR-0001 — Django modular monolith
**Context.** One small team (initially one founder plus Claude Code) building ~30 bounded contexts. Microservices would multiply deployment, observability and consistency work with no benefit at this scale.

**Decision.** One Django 5.2 LTS project. Each bounded context is a Django app under `apps/` with:
- `models.py`: owned tables only.
- `services.py`: write operations, one transaction each.
- `selectors.py`: read operations, tenant- and permission-scoped.
- `api/`: DRF serializers and views.
- `views/`: HTMX pages.
- `tests/`.

Cross-context calls go only through another app's `services`/`selectors`. **import-linter** contracts in CI forbid `from apps.X.models import` outside app X.

**Consequences.** A single deploy and a single database transaction across contexts where needed (e.g. a fee invoice and its posting job). Any context can later be extracted because the boundaries are enforced from day one.

---

## ADR-0002 — Shared schema + RLS by default; dedicated DB and on-prem as premium tiers
*Ported from AccrualPlus ADR-0001.*

**Context.** We expect many small tenants (hundreds to thousands of schools), with a few large groups or ones that need on-prem deployment.

**Options.**
- **A. Shared schema + `tenant_id` + RLS:** low ops cost, one migration run.
- **B. Schema per tenant (`django-tenants`):** catalog bloat, N migration runs per release, and hard cross-tenant platform analytics.
- **C. Database per tenant:** strongest isolation, but connection and instance sprawl.

**Decision.** **A by default; C for Enterprise; on-prem RHEL is C on the school's hardware.** All three run the same migrations and RLS policies, selected by `tenancy_tenant.isolation_tier` and resolved per request by a connection router. We do **not** use django-tenants.

RLS is made robust by:
- `FORCE ROW LEVEL SECURITY` on every tenant table;
- runtime roles that are neither owners nor `BYPASSRLS`;
- the signed context (ADR-0003);
- composite same-tenant foreign keys `(tenant_id, id)`;
- a CI-blocking, auto-generated cross-tenant leakage suite that fails if any tenant table lacks a probe.

**Consequences.** A policy bug is a cross-tenant bug, which is why the leakage suite and migration lint are gates rather than nice-to-haves. Noisy neighbours are handled by per-tenant rate limits, statement timeouts and Celery concurrency caps, with the dedicated tier as the escape valve.

---

## ADR-0003 — HMAC-signed, transaction-local tenant context
*Ported from AccrualPlus ADR-0008.*

**Context.** Plain `SET app.tenant_id` can be set by any code on the connection, including an attacker with SQL injection.

**Decision.**
- Tenant context is set only by `SECURITY DEFINER` entry functions: `ctx.enter_user(session_token)`, `ctx.enter_tenant(session_token, tenant_id)`, `ctx.enter_api_key(key_hash)` and `ctx.enter_system(tenant_id)` (worker/provisioner roles only).
- Each validates the credential and membership, then writes `SET LOCAL` settings plus an HMAC over (context, backend PID, transaction ID). Policies read `ctx.require_tenant_id()`, which verifies the HMAC.
- Django integration: a middleware opens the transaction (`ATOMIC_REQUESTS=True`) and calls the entry function; Celery tasks call `enter_system` through a task base class. Raw `set_config` is refused.

**Consequences.** SQL injection on the app role can reach only tenants the attacker's own credentials could already enter. This costs one indexed lookup per transaction; target < 1 ms p95. Works with PgBouncer transaction pooling.

---

## ADR-0004 — Database role model
*Ported from AccrualPlus `db/roles/00_roles.sql`; renamed with the `edu_` prefix.*

| Role | Login | Purpose |
|---|---|---|
| `edu_owner` | NOLOGIN | Owns schemas and tables |
| `edu_migrator` | LOGIN (CI/deploy only) | Runs migrations; only member of `edu_owner` |
| `edu_runtime` | NOLOGIN | Shared grants for service roles |
| `edu_app` | LOGIN | Web/API requests; RLS applies |
| `edu_worker` | LOGIN | Celery; RLS applies |
| `edu_auth` | LOGIN | Session minting only |
| `edu_provisioner` | LOGIN | Tenant creation/suspension/export |
| `edu_security` | NOLOGIN | Owns security tables (sessions, secrets); not readable at runtime |
| `edu_audit_writer` | NOLOGIN | Owns `audit.append()` |
| `edu_ledger_writer` | NOLOGIN | Owns `ledger.post_entry/reverse_entry/revalue`; only writer of `period_balances` |
| `edu_reporting_ro` | LOGIN | Read-only on `analytics` schema |
| `edu_platform` | LOGIN | Super Admin console; reads **aggregate views only** in `platform` schema |

No service role is a member of the writer roles, and none has `BYPASSRLS`. Statement and idle-in-transaction timeouts are set per role. Every `SECURITY DEFINER` function is registered in `docs/architecture/definer-functions.md` with `SET search_path = pg_catalog`.

**Django impact.** Separate `DATABASES` aliases per role (`default`=app, `worker`, `migrator`, `reporting`, `platform`), each with its own credentials from the vault. `migrate` runs only with `edu_migrator`.

---

## ADR-0005 — Money and dates
*Ported from AccrualPlus ADR-0003 and its README note on dates.*

- Database domain `core.money_amount = NUMERIC(20,6)` always paired with `currency CHAR(3)`; FX rates `NUMERIC(28,12)`.
- Stored amounts are rounded to the currency's minor units at the posting boundary, half-up by default.
- Django: a `MoneyField` composite (amount `DecimalField(max_digits=20, decimal_places=6)` + currency) and a `Money` value object on `decimal.Decimal` with context precision 40. The API carries amounts as **strings** (`"125000.00"`) plus `currency`. A Semgrep rule forbids `float(` on money-named variables.
- Accounting/business dates are `DateField`, compared as dates, never converted through datetimes. `TIME_ZONE="Africa/Lagos"`, `USE_TZ=True` for timestamps.
- v1.0's "integer kobo" rule is **superseded** by this ADR.

---

## ADR-0006 — Hash-chained audit log
*Ported from AccrualPlus ADR-0004.*

- One chain per tenant, plus a platform chain. `audit.append()` is `SECURITY DEFINER` (owner `edu_audit_writer`) and locks `audit.chain_heads[tenant]`. It computes `hash = sha256(prev_hash || canonical_v1(row))`. Actor fields come from the signed context, never from parameters.
- No runtime role can INSERT/UPDATE/DELETE the log directly; triggers block TRUNCATE.
- Daily anchors of changed chain heads go to S3 Object Lock (compliance mode), or MinIO with object lock on-prem.
- A Python verifier (`apps/audit/verify.py`) is tested against PostgreSQL-generated chains (port of AccrualPlus `packages/audit-verify`).
- Django: an `audit.record(event, before, after)` service called from every `services.py` write; the unit of work flushes audit last.

---

## ADR-0007 — Ledger posting through database functions
*Ported from AccrualPlus `phase-1/00-ledger.md`, ADR-0009/0010/0011/0012 and `schema/ledger.sql`.*

**Decision.**
- `ledger.post_entry(entry_id, lock_override_reason)` runs the 11 checks: draft; base currency; period exists; period unlocked or override; accounts valid; dimensions valid; rates resolved and rounded; ≥2 lines; transaction-currency balance; base-currency balance within rounding tolerance; then gap-free number allocation and period-balance update.
- Errors LG001–LG010 map to `apps.finance_ledger.errors.*`.
- Posted rows are immutable. `ledger.reverse_entry` mirrors at the original rate. `period_balances` is maintained in the posting transaction. Dimensions are a validated JSONB map on the line (school dimensions: campus, section, class, house, hostel, department, event, fund, student, staff, vendor).
- The Django ORM builds drafts; posting is a single `cursor.callproc` inside `finance_ledger.services.post()`. This is one of the few sanctioned raw-SQL sites.
- `ledger.check_balances()` runs nightly; any row returned pages the on-call.

**Consequences.** Payments, payroll, inventory and assets cannot bypass period locks, numbering or audit. Golden scenarios (AccrualPlus `06-golden-scenarios.md` plus school scenarios in MASTER_PROMPT §5.4) are the acceptance tests.

---

## ADR-0008 — Transactional outbox
*Ported from AccrualPlus `outbox_and_routing`.*

Every side effect (posting job, SMS, email, push, webhook out, PDF generation) is written to `core.outbox` in the same transaction as the business change. A relay (Celery beat + `SELECT … FOR UPDATE SKIP LOCKED`) dispatches the messages and marks them done. Consumers are idempotent on `outbox.id`. No `transaction.on_commit` sends directly to external services.

---

## ADR-0009 — Identifiers
UUIDv7 primary keys (time-ordered, index-friendly) on every table. Human-facing numbers (admission no., receipt no., invoice no., journal no., staff no.) come from `core.numbering_series` per tenant/school/type/session, configurable formats (e.g. `GMB/2026/0042`), with a gap-free option for receipts and journals.

---

## ADR-0010 — Web UI stack
Server-rendered Django templates with **HTMX** (partial updates), **Alpine.js** (small client state) and **Tailwind** (design tokens per tenant brand).
- **Why:** fewer moving parts than a separate SPA, CSRF and CSP stay simple, and pages work well on slow connections.
- **Rejected:** Next.js SPA, because it adds a second build, client-side auth handling and duplicated validation.
- **Revisit:** if parent/student portals need heavy offline behaviour beyond what a PWA service worker gives.

---

## ADR-0011 — Mobile apps
Native Kotlin/Jetpack Compose (Android) and SwiftUI (iOS) against the versioned DRF API (`/api/v1`), matching the AdhereHR approach. Windows via MSIX (PWA package first). Staff and Kiosk apps get the offline features; the Parent app is online-first with cached reads.

---

## ADR-0012 — Offline sync
Offline-capable flows (roll call, attendance, gate scans, exeat scans, sick-bay visits, tuck-shop sales, CBT answers) write **append-only events** locally (SQLite) with a device ID, a monotonic sequence and a client timestamp.
- The server ingests the events idempotently by `(device_id, seq)`, then applies domain rules: a duplicate scan is ignored, a sale exceeding the wallet balance goes to an exceptions queue, a conflicting roll-call mark is resolved by latest supervisor mark plus an audit note.
- Money is never last-writer-wins. Devices are registered, bound to a campus, and revocable.

---

## ADR-0013 — Charts and infographics
**Apache ECharts** (Apache-2.0, supports maps, works offline when self-hosted).
- A `charts` app returns ECharts option JSON built **only** from metrics in the governed catalogue (`docs/METRICS_CATALOGUE.md`); a `{% chart "metric_id" filters %}` template tag renders it.
- Every chart has a table view, alt text and drill-down URL.
- PDF infographic packs render server-side: ECharts SSR to SVG, embedded in WeasyPrint templates.
- The Nigeria state/LGA GeoJSON is vendored with its licence recorded.

---

## ADR-0014 — Analytics schema
*Ported from AccrualPlus `spec/03-analytics-bi.md`.*

A star schema in `analytics.*` (facts: enrolment, attendance, fees, payments, results, gate events, tickets, payroll; dimensions: date, term, school, class, student-key, staff-key) is refreshed by Celery from the outbox and nightly rebuilds. It is tenant-isolated with the same RLS. Dashboards never query posting tables. Platform-level aggregates go to `platform.*` views with **no child-level rows** and k-anonymity (counts < 5 suppressed).

---

## ADR-0015 — Platform plane vs tenant plane
The Super Admin console is a separate Django URLconf and settings module (`config.settings.platform`), served on `admin.<domain>`. It has its own session cookie name, connects as `edu_platform`, and sits behind IP allowlist/VPN with passkey-only MFA.
- It cannot read tenant tables directly, only `platform.*` aggregate views and tenant metadata.
- Support access to a tenant requires a **support grant** created by the school (time-boxed, reason-coded) and is fully audited in both the platform and tenant chains.

---

## ADR-0016 — Build in the cloud dev workspace now, deploy to AWS later
**Context.** The owner wants to start building immediately in the Claude cloud workspace and move to AWS once funded. The workspace is Ubuntu, keeps files for a limited time, and is not a production host.

**Decision.**
1. **GitHub is the source of truth.** Every working session ends with a push to the private repo.
2. **Everything runs in containers built from Red Hat UBI 9 images** (`ubi9/python-312`, `rhel9/postgresql-16` or `postgres:16` in dev, `redis`), orchestrated by a single `compose.yaml` that works with both Docker (dev workspace, CI) and Podman (RHEL).
3. **Twelve-factor configuration:** all settings come from environment variables; secrets come from env in dev and from a vault in prod. No host paths and no workspace-specific assumptions.
4. **CI (GitHub Actions) is the second environment:** it runs the full test, leakage and security suite on every push, so the code is proven independent of the dev workspace.
5. **Data in dev is seed data only** (the "Greenfield Mixed Boarding College" fixture). No real school data enters the dev workspace.
6. **The AWS move is a deploy, not a port:** Terraform + Ansible bring up RHEL 9 hosts, then the same images are pulled and the same migrations run. A `docs/runbooks/aws-cutover.md` will be written in Phase 1.

**Consequences.** Slightly more set-up now (UBI images, compose that suits Podman too), but no rework later.

---

## ADR-0017 — Production OS and runtime
RHEL 9 with SELinux **enforcing**, rootless Podman containers managed by systemd **Quadlet** units, Nginx in front, and Gunicorn for Django.
- Hardening is automated with Ansible and verified by OpenSCAP (CIS Level 2 Server) in CI against a RHEL 9 VM image and nightly in production.
- The detail is in `docs/RHEL_HARDENING.md`.
- An OpenShift path is documented but not built.

---

## ADR-0018 — Hosting target on AWS (deferred)
**Not decided now, by design.** Decision criteria are fixed so the choice is mechanical later:

| Criterion | EC2 (RHEL 9) + RDS PostgreSQL | Lightsail | On-prem RHEL (per school) |
|---|---|---|---|
| RHEL availability | Yes (RHEL AMIs) | Verify at decision time | Yes |
| `CREATE ROLE` ×12, `pgcrypto`, `citext`, `btree_gist`, `pgaudit` | Verify on a real instance | Verify | Yes |
| Backup retention / PITR | Up to 35 days | 7 days max (AccrualPlus finding) | Self-managed (pgBackRest) |
| Read replica for analytics | Yes | No (AccrualPlus finding) | Self-managed |
| African region | Cape Town (af-south-1) | None (AccrualPlus finding) | In-country |
| Cost at start | Higher | Lower | School-funded |

**Default leaning:** EC2 RHEL 9 + RDS in af-south-1 or eu-west-2, with off-site backups to a second AWS account. Re-check every claim in this table when the decision is made.

---

## ADR-0019 — Field-level encryption
*Ported from AccrualPlus `01-tenancy.md` §5.*

- Restricted fields (medical, counselling, safeguarding narrative, bank account numbers, NIN/BVN, staff ID numbers) are encrypted in the application with per-tenant data keys, wrapped by a KMS key (AWS KMS in prod, Vault Transit or a local key in dev).
- Searchable fields use a separate keyed blind index (HMAC) for equality lookups only.
- Key rotation re-wraps data keys; there are no bulk re-encryptions.

---

## ADR-0020 — Authorisation model
- **RBAC:** roles are bundles of permissions (`module.resource.action`), with tenant-defined custom roles as in AdhereHR `0024_roles`.
- **Relationship rules** come from django-rules predicates: teacher↔class/subject, house parent↔hostel, parent↔child (verified link), nurse↔clinic, DSL↔safeguarding cases.
- **Enforcement points:** DRF permission classes, HTMX view decorators, selectors (querysets pre-filtered) and DB RLS for the tenant boundary.
- **Testing:** the role × resource × action matrix in `docs/PERMISSIONS.md` is machine-readable (`docs/permissions.yaml`, Phase 1) and generates the allowed/forbidden test suite, as AccrualPlus did with 752 checks.

---

## ADR-0021 — Vendors, procurement and inventory adopted from AdhereHR
**Decision (product owner, 2026-12-04).** The vendor register, requisitions, RFQs, purchase orders, goods received notes, vendor invoices with 3-way match, supplier scorecard, AI PO review, and the inventory upgrade (per-site stock, weighted-average cost, approved write-offs, transfers, blind counts, serial tracking) are adopted from AdhereHR:
- `supabase/migrations/0011_procurement.sql`
- `0036_inventory_procurement_upgrade.sql`
- `0010_inventory.sql`
- `functions/src/domains/procurement.ts`, `inventory.ts`

AccrualPlus contributes only what AdhereHR doesn't have: ledger posting, WHT, payment runs and the costing rules.

**What changes in the port** (details in PORTING_LOG §2a):
1. Money: `numeric(14,2)` and JavaScript `Number()` comparisons become `NUMERIC(20,6)` + currency and `Decimal` (ADR-0005).
2. The 3-way match keeps AdhereHR's rule: every PO line fully received, and invoice = PO total. Tolerances become configurable per tenant (default ₦0.01 on amount, 0 on quantity) and partial-invoice support is added.
3. A flagged-match override still needs an authorised role and a reason. In addition, the overrider may not be the person who recorded the invoice (segregation of duties).
4. Vendor bank account numbers are R-class, encrypted (ADR-0019), with change re-verification.
5. "Ready for payment" POs create AP bills that post to the ledger through the outbox (ADR-0007/0008).
6. `org_id` becomes `tenant_id` with signed-context RLS (ADR-0003), replacing the JWT-claim policies.
7. `site` becomes `campus`.

---

## ADR-0022 — Four-way messaging: SMS, WhatsApp, email, then phone call
**Decision (product owner, 2026-12-04).** Every school notice can reach a parent four ways: SMS, WhatsApp, email, then a phone call. App push and the in-app inbox are added where the parent has the app.
- **EMERGENCY and URGENT:** SMS, WhatsApp and email (plus push) go out together, and a phone call follows for anyone not acknowledged (10 min for EMERGENCY, 30 min for URGENT).
- **IMPORTANT:** the chain runs in order and stops once delivered.
- **Two-way:** replies on any of the four channels land in one logged thread.
- **WhatsApp:** uses the WhatsApp Business Platform with pre-approved templates and respects the 24-hour customer-service window.
- **Providers:** each sits behind one `Channel` interface with failover.

Details: `docs/prompts/PARENT_PORTAL_PROMPT.md` §4.

---

## ADR-0023 — One code service (AdhereHR gate-pass pattern)
**Decision (product owner, 2026-12-04).** Reunification codes after an emergency, one-time pickup codes and exeat gate passes all use **codes, not QR-only passes**, so they work on basic phones and can be read aloud. They will use **one code service** that ports the gate-pass code pattern AdhereHR is building now.

**Status:** the gate-pass work is not yet in `tonybanj/adherehr-cloud` (checked 2026-12-04: latest migration 0037, no gate-pass code). Port it when it lands.

**Minimum rules until then:**
- single use;
- expires;
- stored hashed;
- random digits plus a check digit;
- rate-limited, locking after 5 wrong attempts;
- verified together with the holder's photo and a staff ID check;
- never issued to a restricted guardian.

A QR rendering of the same code is optional for app users.

---

## ADR-0024 — Adopt the full AdhereHR solution by integration, not porting
**Decision (product owner, 2026-12-04):** "AdhereHR full solution should be adopted as it saves time on HR/Accounting."

**How:** Sileatii **integrates the live AdhereHR product** for staff records, attendance, leave, payroll, hiring, onboarding, offboarding, performance, compliance, vendors, procurement, inventory and petty cash. Sileatii keeps the general ledger, fees, parent payments, all child data, and teacher-specific academic links. The contract is in `docs/integrations/ADHEREHR_INTEGRATION.md`: SSO with Sileatii as the identity provider, signed events, a service API, and summarised journals posted into the Sileatii ledger.

**Why integrate rather than port:**
- It's far less work, because AdhereHR is already built and tested.
- One HR product to maintain across 247mobileNG.
- Improvements reach both products.
- Child data never leaves Sileatii.

**Rejected alternatives:**
- **Rewrite AdhereHR modules in Django (the previous plan):** slower, and creates two HR codebases.
- **Move the ledger into AdhereHR:** AdhereHR has no general ledger, and school money is child-linked.

**Consequences:**
- Phase 4 becomes "AdhereHR integration".
- ADR-0021's table-by-table port becomes the *capability map*: what Sileatii expects from AdhereHR's procurement and inventory.
- AdhereHR must deliver work items W1–W9.
- Two security domains, with mitigations in §6 of the integration doc.
- On-prem schools need a dedicated AdhereHR instance alongside, which is consistent with AdhereHR's own deployment model.
