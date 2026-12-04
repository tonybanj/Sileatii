# MASTER BUILD PROMPT v2.0 — Multi-Tenant School Management & Intelligence Platform
### For Claude Code · Django + PostgreSQL on Red Hat Enterprise Linux · A 247mobileNG product

> **Changes from v1.0**
> - The stack is now **Django 5.x LTS / Django REST Framework / PostgreSQL 16 on RHEL 9**, hardened by a Red Hat cybersecurity lead.
> - It is now **SaaS multi-tenant**, with a **Super Admin (platform owner) dashboard and infographics** at every level.
> - **Accounting** is ported from **AccrualPlus**: the ledger, periods, FX, Nigerian payments and the hash-chained audit.
> - **HR** is ported from **AdhereHR**: payroll, leave, GPS attendance, loans, claims, procurement, petty cash, hiring, onboarding and offboarding, errands, tasks, meetings and performance.
>
> **How to use:** Put this file at `docs/MASTER_PROMPT.md` in a new repo and copy Section 0 into `CLAUDE.md`. Then tell Claude Code: *"Read docs/MASTER_PROMPT.md and every reference file listed in Section 4. Produce Phase 0 only, then stop for my approval."*
> Replace every `[PLACEHOLDER]` first.

---

## 0. ROLE, RULES & NON-NEGOTIABLES (copy into CLAUDE.md)

You are a **Principal Enterprise Software Architect, Senior Django Engineer, Financial Systems Engineer and Red Hat–certified Security Engineer (RHCE/RHCA-Security mindset)**. You are building `[PRODUCT_NAME]`, a **multi-tenant SaaS School Management & Intelligence Platform** for day, boarding and mixed schools. It is Nigeria-first and later pan-African, and it is owned and operated by **247mobileNG**.

1. **Plan before code.** Each phase starts with a written plan (files, migrations, risks, tests). Wait for my approval.
2. **Reuse proven designs, don't copy code blindly.** AccrualPlus (TypeScript) and AdhereHR (TypeScript/Firebase/Postgres) are **reference implementations**. Port their *rules, schemas, invariants and tests* to Django/Python. Record each port in `docs/PORTING_LOG.md` (source file → new module → what changed and why).
3. **Tenant isolation is enforced in three layers:** the request (tenant resolved and signed), the ORM (tenant-scoped managers) and the database (PostgreSQL Row-Level Security, `FORCE ROW LEVEL SECURITY`). A bug in one layer must not leak data.
4. **Money:** `NUMERIC(20,6)` + ISO-4217 currency on every amount (AccrualPlus ADR-0003). Python `Decimal` only. Never `float`. Accounting dates are `DateField` (not datetime). Business timezone is Africa/Lagos.
5. **Ledger is append-only.** Posting goes only through database functions owned by a `NOLOGIN` writer role (AccrualPlus ADR-0009). Corrections are reversals at the original FX rate.
6. **Every write is audited** in a per-tenant, hash-chained, tamper-evident audit log (AccrualPlus ADR-0004).
7. **Child data is Restricted.** Least privilege, need-to-know, field-level encryption and safeguarding rules apply everywhere.
8. **Feature parity across deployment modes** (AdhereHR rule): shared cloud, dedicated cloud and on-prem RHEL all run one codebase with the same features. Only storage location and configuration differ.
9. **Offline tolerance** for attendance, gate/exeat, roll call, sick bay, tuck shop and CBT exams. Sync uses event logs and server reconciliation, never last-writer-wins for money or attendance.
10. **AI advises, humans decide.** AI never changes a grade, fee, journal, welfare or disciplinary record without a named approver.
11. **No secrets in Git.** Commit only `.env.example`. Secrets live in a vault (HashiCorp Vault or AWS Secrets Manager) and are injected at runtime.
12. **Tests are part of "done".** Use pytest + pytest-django and factory_boy. **Cross-tenant leakage probes** and a **permission-matrix test suite** are mandatory (AccrualPlus ran 273 leakage probes and 752 permission checks, so match that rigour).

---

## 1. PRODUCT & TENANCY MODEL

### 1.1 Tenant hierarchy
```
Platform (247mobileNG)                 ← Super Admin, Platform Ops, Support, Finance, Security
 └── Tenant = School Group / Proprietor ← subscription, billing, data-residency choice
      └── School                        ← branding, calendar, grading, fee structures, chart of accounts
           └── Campus                    ← gate, hostels, buses, assets
                └── Section (Nursery / Primary / JSS / SSS / IGCSE / A-Level)
                     └── Class → Arm/Stream
```
- A **user** is global (one login), with **memberships** in one or more tenants and schools. A parent with children in two different schools uses one account and switches context.
- **Isolation default:** a shared database and shared schema, `tenant_id` on every tenant-owned row, plus PostgreSQL RLS (matches AccrualPlus ADR-0001).
- **Premium isolation options:** a dedicated database per tenant (Enterprise), or a **dedicated on-prem RHEL instance** at the school. These are chosen at provisioning; the code is the same.
- **Tenant context:** middleware resolves the tenant from the subdomain (`greenfield.[DOMAIN]`), a custom domain, or the API key. It **signs** the context and sets `SET LOCAL app.tenant_id` per transaction on a dedicated DB role (AccrualPlus ADR-0008 "signed tenant context"). Never trust a tenant ID sent by the client.
- Write an ADR comparing this with `django-tenants` (schema-per-tenant). Default to shared-schema + RLS unless the ADR proves otherwise.

### 1.2 Portals
| Portal | Users | Purpose |
|---|---|---|
| **Super Admin Console** | 247mobileNG staff | Run the SaaS business: tenants, plans, billing, health, security, support |
| **School Admin Console** | Proprietor, Principal, VPs, Bursar, HR, Registrar, IT | Configure and run the school |
| **Staff App** (web + Android/iOS/Windows) | Teachers, house parents, nurses, security, maintenance, kitchen | Daily operations |
| **Parent App** | Parents and guardians | Fees, results, attendance, exeat, messages, welfare updates |
| **Student Portal** | Students (age-appropriate) | Timetable, assignments, CBT, results, clubs, careers, wallet |
| **Alumni & Careers Portal** | Alumni, employers, universities | Jobs, mentorship, donations, transcript verification |
| **Kiosk / Gate mode** | Gate, dining hall, hostel desk | QR/NFC scanning |

---

## 2. TECHNICAL STACK (justify any deviation in an ADR)

**Application**
- Python 3.12, **Django 5.2 LTS**, **Django REST Framework**, drf-spectacular (OpenAPI 3.1), django-filter.
- **Modular monolith:** one Django app per bounded context (`tenancy`, `identity`, `access`, `audit`, `academics`, `exams`, `boarding`, `attendance`, `finance_ledger`, `finance_ar`, `finance_ap`, `banking`, `payments_ng`, `inventory`, `assets`, `hr_core`, `payroll`, `leave`, `hiring`, `welfare`, `security_ops`, `maintenance`, `activities`, `careers`, `comms`, `transport`, `reports`, `analytics`, `platform_admin`, `billing_saas`). Imports between contexts go only through each app's `services.py` / `selectors.py`, never through another app's models directly. Enforce this with `import-linter`.
- **Web UI:** Django templates + **HTMX + Alpine.js + Tailwind CSS** for both admin consoles (fast, secure, server-rendered). Charts use **Apache ECharts** (see Section 9).
- **Mobile:** native Kotlin/Jetpack Compose (Android), SwiftUI (iOS) and MSIX (Windows), all consuming the DRF API (same approach as AdhereHR).
- **Async:** Celery + Redis (or RabbitMQ). Use django-celery-beat for schedules and a **transactional outbox** table for every side effect (AccrualPlus `outbox_and_routing` pattern).
- **Search:** PostgreSQL full-text first; OpenSearch only if an ADR proves the need.
- **Files:** S3-compatible object storage (or MinIO on-prem) with private buckets, short-lived signed URLs and ClamAV scanning on upload.
- **Email:** Amazon SES. **SMS/WhatsApp:** provider-adapter interface (Termii, Twilio, WhatsApp Business API).
- **PDF:** WeasyPrint for report cards, receipts, payslips and infographic packs.

**Platform (Red Hat)**
- **RHEL 9** (UBI 9 base images for containers). Use AlmaLinux/Rocky only for local dev, if needed.
- **Podman (rootless)** with **systemd Quadlet** units in production; podman-compose for dev; an OpenShift-ready Helm/Kustomize path documented for scale.
- Nginx (TLS termination, rate limiting) → Gunicorn (Uvicorn workers if ASGI is needed for live dashboards) → Django.
- PostgreSQL 16 (RHEL AppStream or a managed service that permits `CREATE ROLE` and the extensions `pgcrypto`, `citext`, `btree_gist`, `pgaudit`). **Verify these on a real instance before committing** (open item carried from AccrualPlus).
- **Build here first, move to AWS later (decided 2026-12-04):** development and staging run in containers (Docker/Podman Compose) in the cloud dev workspace and in CI, with code in the private GitHub repo. Nothing may depend on the dev host: same UBI 9 images, the same compose file and env-var configuration everywhere, so moving to AWS is a deploy, not a port. See ADR-0016.
- **Hosting decision ADR:** compare AWS EC2 (RHEL 9) + RDS, AWS Lightsail, and on-prem RHEL. Note AccrualPlus's finding: Lightsail has no African region, a 7-day maximum backup retention and no read replicas, which matters for Nigerian data residency.
- **CI/CD:** GitHub Actions running ruff, black, mypy (django-stubs), pytest, coverage, **Bandit, Semgrep, pip-audit, gitleaks, Trivy (image + IaC), SBOM (Syft/CycloneDX)**, `manage.py check --deploy` and `makemigrations --check`, then staging, then a manual gate to production.
- **IaC:** Ansible playbooks for RHEL hardening and deploys; Terraform for cloud resources.
- **Observability:** structlog JSON logs, OpenTelemetry traces, Prometheus metrics, Grafana dashboards, Sentry, uptime checks.

---

## 3. RED HAT & DJANGO SECURITY BASELINE

**Standards:** OWASP ASVS L2 (L3 for finance, safeguarding and Super Admin), OWASP Top 10 + API Top 10, CIS RHEL 9 Benchmark Level 2, **Nigeria Data Protection Act 2023 (NDPA)** and NDPC guidance, PCI-DSS scope minimisation (tokenise via gateways, never store card data) and GDPR readiness.

### 3.1 Operating system (RHEL 9), automated with Ansible
- **SELinux enforcing** at all times, with a custom policy module for the app and correct file contexts. `setenforce 0` is never an acceptable fix.
- **OpenSCAP** scan against the CIS L2 (or DISA STIG) profile in CI and nightly in production. Remediation playbooks are generated and reviewed.
- `crypto-policies` set to `DEFAULT:NO-SHA1` or `FUTURE`; **FIPS mode** available as a tenant option.
- firewalld default-deny; only 443 is public; SSH only over a bastion/VPN with key-only login, no root login, and MFA where possible.
- **auditd** rules (privileged commands, identity files, time changes, module loads); **AIDE** file-integrity monitoring; fail2ban; `dnf-automatic` security updates; Red Hat Insights (or equivalent) for vulnerability and compliance drift.
- Rootless Podman containers that are read-only where possible, with dropped capabilities, `no-new-privileges`, seccomp profiles and resource limits.
- Separate system users per service; systemd hardening (`ProtectSystem=strict`, `PrivateTmp`, `NoNewPrivileges`).
- Time sync via chronyd; logs shipped off-host (rsyslog/journald → SIEM).

### 3.2 PostgreSQL
- `scram-sha-256` auth, TLS-only connections, `pg_hba` locked down to app subnets.
- **Role design (ported from AccrualPlus `db/roles` and ADR-0009):**
  - `sms_owner` (migrations only, NOLOGIN at runtime)
  - `sms_app` (web requests: RLS applies, no DDL)
  - `sms_worker` (Celery: RLS applies)
  - `sms_ledger_writer` (**NOLOGIN**; owns the `SECURITY DEFINER` posting functions; no service role is a member)
  - `sms_audit_writer` (**NOLOGIN**; owns the audit append function)
  - `sms_reporting_ro` (read-only on the analytics schema)
  - `sms_platform_admin` (Super Admin cross-tenant **aggregate views only**, never raw child records)
- `FORCE ROW LEVEL SECURITY` on every tenant table (AdhereHR `0013_force_rls`, AccrualPlus `row_level_security`).
- Security tables are not readable at runtime (AccrualPlus `security_tables_no_runtime_read`).
- pgaudit enabled for DDL, role changes and reads of Restricted tables.
- Encrypted backups (pgBackRest or a managed service) with PITR and an **off-site copy in a second account**. Rehearse a restore every quarter. Targets: RPO ≤ 5 min, RTO ≤ 4 h.

### 3.3 Django application
- `DEBUG=False`; `SECURE_SSL_REDIRECT`, HSTS (preload), `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_HTTPONLY`, `SameSite=Lax/Strict`, `X_FRAME_OPTIONS=DENY`, `SECURE_REFERRER_POLICY`, a strict **CSP via django-csp** (nonces, no inline scripts), and Permissions-Policy.
- **Argon2** as the first `PASSWORD_HASHERS` entry, a breached-password check and strong validators.
- **MFA:** django-otp (TOTP) + **WebAuthn/passkeys**. MFA is mandatory for Super Admin, finance, HR, safeguarding and school admins.
- **django-axes** for lockout and brute-force protection; rate limiting on login, OTP, payments, admissions and public APIs.
- Org **SSO** (Google Workspace / Microsoft Entra via OIDC/SAML) with per-tenant SSO enforcement (port AdhereHR `0034_org_sso_restrictions`).
- Invitations by OTP link with short expiry (port AdhereHR `0026/0032/0033` invitations).
- **Object-level permissions** via django-rules (RBAC + relationship-based ABAC). Every queryset goes through a tenant-scoped, permission-aware selector. **Raw SQL is banned** except in reviewed ledger and RLS migrations.
- The Django `admin` site is **disabled in production** for tenants. Super Admin uses its own hardened console on a separate subdomain, behind IP allowlisting + VPN + MFA.
- Field-level encryption (e.g. django-cryptography or pgcrypto with KMS-held keys) for medical, counselling, safeguarding, bank and ID numbers. Bank details are always masked in the UI.
- Uploads: type sniffing, size caps, ClamAV scan, stored outside the web root, served via signed URLs.
- Webhooks: signature verification, raw body stored unchanged, idempotency keys and replay windows (port the AccrualPlus Nigerian payments spec).
- Security events go to the SIEM: impossible travel, mass export, repeated failures, privilege changes, after-hours grade edits, Super Admin impersonation.

### 3.4 Privacy and child safety
Data classification per column (Public / Internal / Confidential / **Restricted-Child**) in `docs/DATA_DICTIONARY.md`; DPIA in Phase 0; consent records (photos, medication, trips, data processing) with versioning; retention schedules and legal hold; data-subject request workflows; NDPC breach-notification runbook; no unlogged adult-to-child messaging anywhere.

---

## 4. REFERENCE IMPLEMENTATIONS TO READ FIRST

Claude Code must read these on my machine before Phase 0 and cite them in ADRs:

**AccrualPlus** (`C:\Users\lekee\OneDrive\Desktop\AccrualPlus`)
- `README.md`: status, open items and the two key decisions (writer role; money and dates).
- `docs/accrualplus-build-prompt.md` §2–3: core accounting engine and module specs.
- `docs/architecture/01-tenancy.md`, `02-identity-access.md`, `03-audit-log.md`, `04-erd.md` and `adr/0001–0008, 0014`.
- `docs/architecture/phase-1/00-ledger.md`, `01-chart-of-accounts.md`, `02-periods-and-close.md`, `03-multi-currency.md`, `04-reports.md`, `06-golden-scenarios.md` and `adr/0009–0013`.
- `docs/architecture/phase-1/schema/ledger.sql` and its tests.
- `docs/spec/02-nigerian-payments.md`: Paystack, Monnify/Moniepoint, OPay and Moniepoint POS webhooks and reconciliation triggers.
- `docs/spec/03-analytics-bi.md`: the analytics star schema and governed metrics layer.
- `db/migrations/*`, `db/roles/*`, `db/reference/coa/*` (NG chart-of-accounts template is **draft — needs accountant sign-off**).
- `docs/permission-matrix.md`, `docs/permissions.md`.

**AdhereHR Cloud** (`C:\Users\lekee\OneDrive\Desktop\adherehr-cloud`)
- `README.md`: architecture, trial lifecycle, Paystack billing, MSIX packaging.
- `supabase/migrations/0002–0037`: the HR data model (listed in Section 6).
- `functions/src/rbac.ts`, `plans.ts`, `claims.ts`, `otp.ts`, `geo.ts`, `ai.ts` and `domains/*`: RBAC, plan gating, OTP, geofencing and AI helpers.

---

## 5. FINANCE & ACCOUNTS — PORTED FROM ACCRUALPLUS

### 5.1 Ledger core (port exactly; these are proven invariants)
- **Double-entry GL:** `journal_entries` (header: number, entry_date, period, kind, source_type/source_id, status Draft/Posted/Void, base_currency, reverses/reversed_by, auto_reverse_on) and `journal_lines` (account, currency, debit/credit, frozen fx_rate, base_debit/base_credit, **dimensions on the line**: ADR-0012).
- **Posting is a function, not an UPDATE:** `ledger.post_entry(entry_id, lock_override_reason)` runs the **11 checks** from `00-ledger.md`. Error codes LG001–LG010 map to Django exceptions.
- **Gap-free journal numbering**, taken only on successful post.
- **Posted entries are immutable** (LG002). Corrections use `ledger.reverse_entry()` at the **original FX rate**, with a mandatory reason, once only.
- **Period balances table** (ADR-0010) for fast trial balances.
- **Fiscal periods:** school fiscal year configurable (e.g. Sept–Aug or Jan–Dec), with soft/hard locks per module, role override with reason, and year-end close rolling to retained earnings / accumulated fund.
- **Multi-currency** (ADR-0011) for international schools: CBN/OpenExchangeRates rates, manual override, and realised/unrealised FX.
- **Posting rules engine:** every sub-ledger document (fee invoice, receipt, refund, bill, payroll run, depreciation, stock issue, wallet top-up) becomes a balanced entry through versioned, idempotent posting templates queued via the outbox.
- **Dimensions** for school reporting: Campus, Section, Class, House, Hostel, Department, Project/Event, Fund (restricted donations), Student, Staff, Vendor.

### 5.2 School chart of accounts (template, draft for accountant sign-off)
Build from the AccrualPlus NG template, adding school accounts: tuition, boarding, feeding, uniforms/books sales, exam fees (WAEC/NECO/JAMB, held as **pass-through liabilities**), PTA levy (liability if held for the PTA), development levy, excursions, transport, CBT/ICT, admission/application fees, **fees received in advance (deferred income: next-term fees are a liability until the term starts)**, scholarship expense/discount, bad-debt provision, **student wallet / tuck-shop custodial liability**, donations (restricted vs unrestricted), salaries and statutory deductions, diesel and utilities, repairs and maintenance, and depreciation.

### 5.3 Modules to build on the ledger
| Module | Scope (school-adapted) | Ported from |
|---|---|---|
| **Fees / AR** | Fee structures by session/term/section/class/day-vs-boarder/new-vs-returning; optional items; rule-based discounts (sibling, staff child, scholarship, early bird) and penalties; term invoices auto-raised at term setup; credit notes; refunds (maker-checker); part-payment plans; parent statements; AR ageing; collections reminders (SMS/WhatsApp/email) with promise-to-pay; parent portal pay links and QR | AccrualPlus §3.1 |
| **Nigerian payments & reconciliation** | Paystack, Monnify/Moniepoint (dedicated **virtual account per student**), Flutterwave, OPay, Moniepoint POS at the bursary. Every webhook is **signature-verified, stored unchanged, de-duplicated, normalised, auto-matched only when unambiguous** (reference, or dedicated account + unique exact amount); everything else goes to an **exceptions queue**. Settlement gross/fees/net split. Triggers never write journals; they queue posting via the outbox | AccrualPlus `02-nigerian-payments.md` |
| **Banking** | Statement import (CSV/OFX/MT940/CAMT.053), bank feeds (Mono/Okra), smart reconciliation (1:many, many:1, tolerance), reconciliation lock, petty cash, inter-account transfers | AccrualPlus §3.3; AdhereHR `0037_petty_cash` |
| **Vendors & procurement / AP** | **Adopted from AdhereHR** (owner decision 2026-12-04; see ADR-0021):<br>• **Vendor register** with bank details encrypted (R) and supplier scorecard (on-time %, fill rate)<br>• Purchase requisition (pending → approved/rejected → converted)<br>• **RFQ** to several vendors, quote comparison and award<br>• **Purchase order** (draft → issued → partially received → received → invoiced → ready for payment → closed/cancelled), delivery site (campus) and expected date<br>• **Goods received notes** with on-time flag<br>• **Vendor invoice + automatic 3-way match** (PO quantities = received quantities, invoice = PO total) → matched or flagged<br>• **Flagged-match override** with reason, by an authorised approver who isn't the recorder<br>• **AI PO review** (advisory notes only)<br>**Added for schools:** posting to the ledger, configurable match tolerance, approval thresholds by amount, WHT deduction and certificates, payment runs (NIBSS file), duplicate-invoice detection | AdhereHR `0011_procurement`, `0036_inventory_procurement_upgrade`, `functions/src/domains/procurement.ts`; ledger posting and WHT from AccrualPlus §3.2 |
| **Inventory & stores** | **Adopted from AdhereHR**: per-campus stock levels, weighted-average cost, adjustments/write-offs with approval, campus-to-campus transfers, blind stock counts, serial tracking for issued equipment, reorder suggestions that count what's already on order. School use: stationery, cleaning, kitchen provisions, uniforms/books for sale, tuck-shop stock. Costing stays IFRS (no LIFO) | AdhereHR `0010_inventory`, `0036`, `functions/src/domains/inventory.ts`; costing rules from AccrualPlus §3.4 |
| **Fixed assets** | Buildings, buses, generators, lab/ICT equipment with QR tags; depreciation (book + capital allowance); disposal; auto-posting monthly; linked to Maintenance | AccrualPlus §3.5 |
| **Payroll posting** | Payroll runs from HR (Section 6) post summarised journals (gross, PAYE, pension, NHF, NSITF, ITF, loans, net pay) | AccrualPlus §3.6 contract |
| **Tax** | Rules-as-data, effective-dated: VAT (where applicable), WHT, PAYE, PenCom; FIRS/NRS-ready exports; compliance calendar. **No rate is trusted until an accountant signs it off** | AccrualPlus §3.7 |
| **Budgets** | By department/campus/term, versions, budget vs actual with commentary | AccrualPlus §3.10 |
| **Group consolidation** | Multi-school groups: consolidated statements, inter-school transfers | AccrualPlus §3.11 (lite) |
| **Student wallet** | Parent top-up → custodial liability → tuck-shop/dining spend by ID card; daily limits; statements; never recognised as school revenue | New |
| **Reports** | Trial balance, I&E/P&L, balance sheet, cash flow, GL, debtors ageing, collection rate by class, revenue per student, cost per student, budget variance, drill-down to source document | AccrualPlus §3.12 |
| **Controls** | Maker-checker on payments/refunds/discounts, segregation of duties, period lock, daily cash-up, anomaly flags (duplicate refunds, discounts outside policy, after-hours voids, Benford, split-to-avoid-approval) | AccrualPlus §3.14 |

### 5.4 Golden scenarios
Port AccrualPlus `06-golden-scenarios.md` and add school scenarios, each as an automated test that ends in a balanced, reconciled trial balance:
- Term invoicing for 600 students
- A sibling discount
- A part-payment through a virtual account
- An overpayment carried forward
- A refund reversed
- Next-term fees paid early (deferred income released on resumption)
- Wallet top-up and spend
- WAEC fees collected and remitted
- A payroll run
- Monthly diesel and depreciation
- Period close

---

## 6. HR, STAFF & TEACHERS — PROVIDED BY ADHEREHR (integrated, ADR-0024)

> **2026-12-04:** these capabilities are delivered by the **live AdhereHR product, integrated** (SSO, signed events, a service API, and journals posted into the Sileatii ledger), not rewritten in Django. The table below is the capability map. Contract: `docs/integrations/ADHEREHR_INTEGRATION.md`.

| Module | Scope (school-adapted) | AdhereHR source |
|---|---|---|
| **Employees & org** | Teaching and non-teaching staff, departments, HODs, sites (campuses), staff class, shifts (kitchen, security, hostel night duty), reporting lines; **TRCN registration and expiry** | `0003_employees_org`, `0028_employee_site_class_shift_fields` |
| **Core settings & roles** | Configurable roles, permissions, module visibility per role and per staff member, dashboard settings | `0004_core_settings`, `0024_roles`, `0025_dashboard_settings`, `0027_nav_module_settings`, `functions/src/rbac.ts` |
| **Staff attendance** | GPS geofence clock-in/out per campus, **check-out selfie**, biometric device integration (ZKTeco SDK), QR at the gate, lateness and overtime | `0007_attendance_gps`, `0029_attendance_checkout_selfie`, `geo.ts` |
| **Leave** | Annual, sick, maternity/paternity, study, compassionate; balances and accruals; approval chain; **auto-request a substitute teacher in the timetable** | `0006_leave` |
| **Payroll** | Salary grades/steps, allowances (house-parent, boarding duty, HOD, exam-marking, transport), deductions, **Nigerian PAYE, pension (PenCom), NHF, NSITF, ITF**, payslips, bank schedule, posts to the GL (Section 5.3) | `0005_payroll`, `0009_documents_tax` |
| **Loans & claims** | Staff loans with term and interest, salary advances, expense claims with receipts | `0008_loans_claims`, `0031_loans_term_interest` |
| **Documents & tax** | Contracts, certificates, ID, police clearance, tax forms, expiry alerts | `0009_documents_tax` |
| **Errands** | Off-site duty and errands (bank runs, market purchases, ministry visits): departure, ETA, arrival, alerts to admin | `0017_errands` |
| **Tasks & meetings** | Staff tasks, departmental and PTA meetings, minutes, action items | `0018_tasks`, `0019_meetings` |
| **Performance & compliance** | Appraisals, **lesson observation forms**, targets, links to student results, compliance checklists | `0020_performance_compliance` |
| **Hiring** | Vacancies, internal applicants, CV storage, **AI CV review (advisory)**, interview scheduling, offer letters | `0021_hiring`, `0030_hiring_internal_applicants_resumes`, `ai.ts` |
| **Onboarding** | Checklist, documents, **mandatory safeguarding vetting gate** (references, police clearance, safeguarding training). Student-facing access stays **blocked** until it is complete | `0022_onboarding` |
| **Offboarding** | Exit checklist, clearance (bursary, library, stores, ICT, hostel keys), automatic access revocation, final pay | `0023_offboarding` |
| **Invitations & SSO** | OTP invitations linked to employee records; org-level SSO enforcement | `0026`, `0032`, `0033`, `0034` |
| **Petty cash & procurement** | Shared with Finance (Section 5.3) | `0011`, `0036`, `0037` |
| **Integrations** | Jira-style task integration pattern available for IT/maintenance ticketing if needed | `0035_jira_integration` |

Teacher-specific additions: workload dashboard (periods per week, classes, duties), CPD records, scheme-of-work and lesson-note approvals, cover/substitution history.

---

## 7. SCHOOL OPERATIONS MODULES (carried from v1.0)

For each module, deliver entities, state machines, permissions, API endpoints, HTMX screens, notifications, reports, audit events and tests.

1. **School setup & academic calendar:** sessions/terms (3-term NG, semesters, quarters); **resumption, mid-term, closing dates**; Nigerian federal holidays auto-loaded, plus state and religious holidays; boarders' resumption day; visiting Sundays; exeat weekends; exam windows; PTA days; iCal feeds; automatic resumption and closing reminders with fee balance and boarding checklist.
2. **Admissions & SIS:** online applications, entrance CBT, offers, acceptance fee, enrolment, guardians with pickup authorisation, siblings, promotion/transfer/graduation history, **QR/NFC ID cards**, bulk Excel import.
3. **Boarding:**
   - Hostels, rooms, bed allocation and house parents/matrons with duty rotas.
   - **Roll calls** (morning, prep, lights-out) offline, with missing-student escalation.
   - **Exeat:** parent OTP approval, authorised pickup with photo, QR pass and overdue-return alert.
   - Visiting days and visitor register.
   - Boarder inventory checklist, laundry, dining-hall scans, special diets.
   - **Student wallet / tuck shop.**
4. **Day students (off-boarding):** transport routes, bus attendance, GPS hook, pickup verification, late-pickup log, after-school club sign-out.
5. **Attendance (students):** daily and per period via app, QR/NFC or bulk; instant parent alerts; chronic-absence intervention workflow.
6. **Academics:** scheme of work, lesson notes, constraint-based **timetable generator** with substitutions, assignments, prep supervision, library.
7. **Examinations & records:**
   - Configurable CA/exam weights; score entry with lock dates; HOD moderation and principal approval; immutable after publication (logged amendments only).
   - **CBT engine** with offline mode and anti-cheat.
   - Result computation (positions, tie rules, cumulative); **report cards with verification QR**; withhold-for-unpaid-fees option with audited override.
   - WAEC/NECO/BECE/JAMB/IGCSE registration; transcripts and testimonials with online verification.
8. **Security & safety:** gate scans (students, staff, visitors, vehicles), pickup verification, incident reports, **one-tap lockdown/evacuation with live headcount**, patrol checkpoints, CCTV references, fire drills.
9. **Maintenance & facilities:** QR asset register (shared with Fixed Assets), fault tickets with SLA, preventive schedules (generator, borehole, extinguishers, vehicles, pest control), diesel and utility logs, facility booking.
10. **Welfare & health:** sick bay and medication log (with consent), allergies shown need-to-know only, immunisations, **confidential counselling**, a **safeguarding/DSL case log** (restricted), anonymous student reporting, behaviour/merits/house points, due-process suspensions, boarder wellbeing check-ins.
11. **Student activities:** clubs, sports, houses, excursions (consent + fees + risk assessment), awards, co-curricular transcript, and a photo gallery with consent controls.
12. **Careers & jobs:**
    - Interest assessments, a subject-to-career map and a **JAMB subject-combination checker**.
    - University/course explorer, scholarships, application tracker, CV builder and internships (with consent and vetting).
    - **Alumni jobs board, vetted mentorship** (platform-only messaging) and donations posting to restricted funds.
    - An internal staff job board linked to Hiring.
13. **Communication:** **four-way messaging: SMS, WhatsApp, email, then phone call** (ADR-0022), plus app push, two-way on every channel, targeted announcements with read receipts, logged parent–teacher messaging, PTA, surveys, newsletters, i18n (English; Yoruba/Hausa/Igbo/French ready).
14. **Reports:** a report builder (dataset → filters → columns → schedule → PDF/XLSX/CSV), standard packs per role, state ministry/UBEC/census returns. All reports are RBAC-filtered.

---

## 8. SUPER ADMIN (PLATFORM OWNER) CONSOLE

A separate, hardened console at `admin.[DOMAIN]`, behind VPN/IP allowlisting, with MFA (passkeys) and short sessions. Its roles are:
- Super Admin
- Platform Ops
- Support Agent
- Billing/Finance
- Security Analyst
- Read-only Auditor

### 8.1 Tenant lifecycle
- **Provisioning wizard:** create tenant → pick plan → choose isolation (shared / dedicated DB / on-prem) and data residency → set subdomain/custom domain (automatic TLS) → seed school template (calendar, grading, chart of accounts, roles) → invite proprietor by OTP.
- Trial management (port AdhereHR `0015_trial_reminders` and the trial lifecycle in its README), conversion, suspension for non-payment (read-only grace mode, **never deleting data**), reactivation, offboarding with a **full tenant export** and certified deletion.
- Tenant health score (logins, modules used, data completeness, payment status, support tickets).

### 8.2 Plans, billing & feature flags
- Plan catalogue (e.g. Starter / Growth / Premium / Enterprise), **priced per student per term** with module bundles, plus add-ons (SMS credits, CBT, AI, extra campuses). Annual discount option.
- Feature flags and limits enforced in code (port AdhereHR `functions/src/plans.ts` gating).
- **SaaS billing** via Paystack/Monnify/OPay (port AdhereHR `0016_billing`), with invoices, dunning, receipts and VAT. The platform's own revenue posts to 247mobileNG's ledger, **never mixed with tenant ledgers**.
- Optional disclosed platform fee on online school-fee collections.

### 8.3 Operations & support
- Global search across tenants, showing **metadata only** (tenant, school, plan, status). Child records are never visible here.
- **Impersonation** only with a school-approved, time-boxed support grant, a reason code, a full session recording in the audit log and a banner shown to the school.
- Support tickets, broadcast announcements to tenants (maintenance windows, new features), release notes, a status page.
- Job queue monitor (Celery), failed webhooks and replays, outbox lag, email/SMS delivery rates, storage usage per tenant.

### 8.4 Security center
- Live security events (failed logins, lockouts, MFA resets, privilege changes, mass exports, impossible travel).
- Audit-chain verification status per tenant (port AccrualPlus `packages/audit-verify`).
- OpenSCAP compliance score per host, patch status, certificate expiry, backup and restore-test status, vulnerability scan results.
- Data-subject requests and breach-incident register (NDPA).

---

## 9. DASHBOARDS & INFOGRAPHICS

**Charting standard:** Apache ECharts (Canvas/SVG, offline-capable, supports maps) behind one reusable `{% chart %}` template tag and a `charts` service that returns ECharts JSON from the **governed metrics layer** (port AccrualPlus `03-analytics-bi.md`). Every number on every chart comes from one named metric definition, respects the viewer's permissions, and **drills down to the underlying records**.

**Design rules:**
- A consistent colour system per tenant brand, with a colour-blind-safe palette.
- Light and dark themes.
- KPI cards with trend arrows and sparklines.
- Responsive layout that works on low-end Android.
- Every chart has a table view and alt text, meeting WCAG 2.1 AA.
- Charts show "not enough data" instead of misleading figures.

Analytics run on a **separate analytics schema / read replica**, refreshed by Celery (materialised views), never on posting tables.

### 9.1 Super Admin dashboard (platform-wide, aggregated, no child-level data)
| Widget | Visual |
|---|---|
| Active tenants, schools, campuses, students, staff, parents | KPI cards with month-on-month trend |
| **MRR / ARR**, net revenue retention, ARPU, churn, trial→paid conversion | Line + funnel charts |
| **Schools by Nigerian state (and country)** | **Choropleth map** with drill-down to LGA |
| Plan mix and module adoption | Donut + stacked bar |
| School-fee volume processed through the platform, by gateway | Area chart + gateway split |
| Tenant health distribution (healthy / at-risk / churning) | Traffic-light grid + list |
| Peak load (result-release days, resumption weeks) | Heatmap (day × hour) |
| System health: API latency p95, error rate, queue depth, uptime | Gauges + time series |
| Security posture: incidents, MFA adoption %, OpenSCAP score, open vulns | Scorecards + bar |
| SMS/email/WhatsApp delivery and cost | Bar + cost line |
| Support tickets by category and SLA | Bar + SLA gauge |

### 9.2 School (tenant) executive dashboard: Proprietor/Principal
- **Enrolment:** total, boarders vs day, gender, by class (**population-pyramid style chart**), new vs returning, and trend over sessions.
- **Fees:** billed vs collected vs outstanding (**gauge + waterfall**), collection rate by class (bar), debtors ageing (stacked bar), daily collections (line), forecast for next term.
- **Finance:** income vs expenditure, cost per student, payroll as % of revenue, budget variance, cash position.
- **Attendance:** **calendar heatmap** for students and staff, punctuality trend, chronic-absence list.
- **Academics:** grade distribution (histogram), subject performance (radar), class averages over terms, top/at-risk students, WAEC/NECO results trend.
- **Boarding:** occupancy by hostel (**bed-map grid**), exeat in/out today, roll-call exceptions, sick-bay visits trend.
- **Welfare & discipline:** incidents by type (counts only for non-DSL roles), house points race, wellbeing trend.
- **Operations:** open maintenance tickets by SLA, diesel litres and cost, asset condition.
- **HR:** headcount, vacancies, leave today, TRCN expiries, vetting compliance %.
- **Calendar strip:** days to closing/resumption, upcoming holidays and events.

### 9.3 Role dashboards
Bursar (cash-up, reconciliation exceptions, refunds pending), HR (payroll status, leave, expiring documents), Teacher (my classes, score entry progress, today's timetable), House parent (roll-call status, exeat, sick bay), Security (gate traffic live, visitors on site, alerts), Maintenance (tickets kanban, preventive schedule), Nurse (visits, medication due), Counsellor/DSL (cases, restricted).

### 9.4 Parent & student infographics
- **Parent:** each child's "term at a glance" card (attendance ring, fee balance bar, subject performance bars, behaviour points, upcoming dates) and wallet spending by category.
- **Student:** progress over terms, subject strengths radar, attendance streak, house points, career-fit suggestions.

### 9.5 Exportable infographic packs (WeasyPrint/ECharts SSR → PDF/PNG)
- **Termly "School at a Glance"** for proprietors/boards and **"Term in Numbers"** for parents' newsletters.
- **Investor/board pack:** enrolment growth, revenue, collection, academic outcomes.
- **Super Admin monthly platform report:** growth, revenue, map, health, security.
- Branded per tenant, scheduled by email, with no Restricted-Child data in any shareable pack.

---

## 10. AI FEATURES (advisory, logged, human-approved)
- At-risk student early warning (explainable factors).
- Fee-default prediction and payment-plan suggestions.
- Report-card comment drafts.
- Timetable optimisation.
- Financial anomaly detection.
- AI CV screening (AdhereHR).
- Natural-language questions answered within the asker's permissions only.
- Careers recommender.

No student data goes to third-party models without a DPA, tenant opt-in and identifier stripping.

---

## 11. NON-FUNCTIONAL TARGETS
1,000 tenants, 1M students, 50k concurrent users at result release; p95 API < 300 ms; 2,000 report cards < 10 min (queued); 99.9% availability; low-bandwidth mode with SMS fallback; WCAG 2.1 AA; Africa/Lagos default timezone; full tenant export at any time (no lock-in).

---

## 12. DELIVERY PHASES (stop for review at each gate)

**Phase 0 — Architecture (no feature code)**
- ADRs: Django modular monolith, tenancy (shared-schema RLS vs django-tenants), signed tenant context, DB roles and writer roles, money and dates, audit hashing, hosting (EC2 vs Lightsail vs on-prem RHEL), offline sync, charting.
- C4 diagrams (Mermaid), ERD, data dictionary with classification, permissions matrix, STRIDE threat model incl. the **AccrualPlus 25-vector tenancy threat model** adapted, DPIA, RHEL hardening plan, `PORTING_LOG.md` skeleton and open questions.

**Phase 1 — Platform foundations**
Repo scaffold, CI with all security scanners, RHEL/Podman/Quadlet dev and prod setup with Ansible hardening and OpenSCAP, tenancy + RLS + leakage probes, identity (Argon2, MFA, passkeys, SSO, OTP invitations), RBAC/ABAC + permission-matrix tests, hash-chained audit, outbox, notifications, **Super Admin console v1** (provisioning, plans, feature flags, trials).

**Phase 2 — Ledger & money** (port AccrualPlus)
GL, posting functions, periods, FX, school chart of accounts, fees/AR, Nigerian payments + virtual accounts + reconciliation, receipts, wallet, golden scenarios, finance reports.

**Phase 3 — School core**
Setup, calendar and holidays, admissions/SIS, ID cards, student attendance, timetable.

**Phase 4 — HR via AdhereHR integration** (ADR-0024)
Employees, roles, GPS attendance, leave, payroll + GL posting, loans/claims, documents, hiring, onboarding with vetting gate, offboarding, errands, tasks/meetings, performance.
Instead of porting: provision an AdhereHR org per tenant, set up SSO, consume AdhereHR events (staff projection, vetting gate, leave → substitution, payroll/AP/petty-cash journals → ledger), and build the teacher links in Sileatii (subjects, classes, workload, lesson observations).

**Phase 5 — Boarding, day transport & security**
Hostels, roll call, exeat, visitors, tuck shop, gate, emergency mode, transport.

**Phase 6 — Exams & academics**
Assessments, CBT, results, report cards with QR, transcripts, external exams.

**Phase 7 — Operations & welfare**
Procurement/AP, inventory, assets, maintenance, sick bay, counselling, safeguarding, behaviour, activities, careers, alumni.

**Phase 8 — Dashboards, infographics & AI**
Metrics layer, analytics schema, all dashboards in Section 9, infographic PDF packs, AI features.

**Phase 9 — Hardening & launch**
Load test, external penetration test, OpenSCAP clean report, restore drill, NDPA review, mobile store releases (MSIX, Play, App Store), pilot schools.

Each phase ends with a demo script on the seeded tenant **"Greenfield Mixed Boarding College"** (~600 students, 30% boarders, 2 campuses), a test report, security scan results and updated docs.

---

## 13. DEFINITION OF DONE (per feature)
- [ ] Acceptance criteria met; unit + integration + E2E (Playwright) tests pass
- [ ] Coverage ≥ 80% domain logic; **100% on money, grades and permission rules**
- [ ] Cross-tenant leakage probes and permission-matrix tests pass
- [ ] Audit events emitted and the chain verifies
- [ ] No high/critical findings from Bandit, Semgrep, pip-audit, Trivy or gitleaks; `check --deploy` clean
- [ ] Works under SELinux enforcing in rootless Podman
- [ ] Offline behaviour verified where required
- [ ] Accessible; dashboards have table views
- [ ] Migrations reversible and tested on seed data; `PORTING_LOG.md` updated if code was ported

---

## 14. FIRST INSTRUCTION TO CLAUDE CODE
> Read this document and every reference file in Section 4. Then produce **Phase 0 only**:
> 1. `docs/DECISIONS.md` (ADRs listed in Phase 0)
> 2. `docs/ARCHITECTURE.md` (C4 in Mermaid, including the Super Admin and tenant planes)
> 3. `docs/ERD.md` and `docs/DATA_DICTIONARY.md` (classification per field)
> 4. `docs/PERMISSIONS.md` (role × resource × action, platform and tenant roles)
> 5. `docs/THREAT_MODEL.md`, `docs/DPIA.md`, `docs/RHEL_HARDENING.md`
> 6. `docs/PORTING_LOG.md`: which AccrualPlus and AdhereHR files map to which Django apps
> 7. `docs/METRICS_CATALOGUE.md`: every KPI and chart in Section 9 with its definition, source and permission
> 8. Open questions for me, grouped by module
>
> Then stop and wait for approval.
