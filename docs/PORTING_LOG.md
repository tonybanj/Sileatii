# Porting Log

What we reuse from **AccrualPlus** (`tonybanj/AccrualPlus`, parked 2026-11-13, Phase 0 + 1 built and green) and **AdhereHR Cloud** (`tonybanj/adherehr-cloud`), and how it changes in Django. We port **rules, schemas, invariants and tests**, not TypeScript code.

Status: **Planned** → In progress → Ported (tests green) → Verified (golden scenarios pass).

## 1. From AccrualPlus

| Source | Target (Django app / SQL) | What carries over | What changes | Phase | Status |
|---|---|---|---|---|---|
| `db/roles/00_roles.sql` | `db/roles/00_roles.sql` (edu_*) | Role set, no BYPASSRLS, NOLOGIN writers, per-role timeouts | Prefix `edu_`; add `edu_platform`, `edu_reporting_ro` | 1 | Planned |
| `db/migrations/*foundation*, *tenant_context*, *row_level_security*` | `apps/tenancy`, `db/sql/ctx.sql` | Signed context functions, RLS policy templates, composite FKs | Called from Django middleware and Celery base task | 1 | Planned |
| `db/migrations/*audit_log*`, `*audit_link_counterpart*` + `packages/audit-verify` | `apps/audit` + `db/sql/audit.sql` | Per-tenant hash chain, canonical v1, chain heads, WORM anchors | Verifier rewritten in Python; Django `audit.record()` service | 1 | Planned |
| `*outbox_and_routing*` | `apps/core/outbox` | Outbox table, routing, relay with SKIP LOCKED | Relay is a Celery beat task | 1 | Planned |
| `*identity*`, `*auth_and_grants*`, `*security_tables_no_runtime_read*` | `apps/identity`, `apps/access` | Session minting role, security tables unreadable at runtime, API keys hashed | Django auth backend over these tables; django-otp + WebAuthn | 1 | Planned |
| `*data_exports*` | `apps/files/exports` | Export job model, watermarking, audit | School-specific export types | 1 | Planned |
| `docs/architecture/01-tenancy.md` §7 (25 vectors) | `docs/THREAT_MODEL.md` §2 + leakage suite | Vectors and probes | Probe generator in pytest | 1 | Planned |
| `apps/api/test/leakage`, `test/matrix` | `tests/leakage`, `tests/matrix` | Test approach: auto-generated per table / per permission | pytest parametrisation | 1 | Planned |
| `phase-1/schema/ledger.sql` + tests | `db/sql/ledger.sql`, `apps/finance_ledger` | `post_entry` 11 checks, LG001–LG010, immutability guard, reversal at original rate, gap-free numbering, period balances, `check_balances` | Python service wrappers; errors → exceptions | 2 | Planned |
| `phase-1/01-chart-of-accounts.md` + `db/reference/coa/NG.2026.1.json` (58 accounts, **draft**) | `apps/finance_ledger/fixtures/coa_NG_school.json` | NG base chart | **Add school accounts** (MASTER_PROMPT §5.2); accountant sign-off required | 2 | Planned |
| `phase-1/02-periods-and-close.md` | `apps/finance_ledger` | Soft/hard locks, override with reason, year-end close | School fiscal year presets | 2 | Planned |
| `phase-1/03-multi-currency.md`, ADR-0011 | `apps/finance_ledger/fx` | Rate on line, 7-day lookback, rounding account | CBN rate import job | 2 | Planned |
| ADR-0012 dimensions | `ledger.dimensions` | JSONB validated map | School dimension set preloaded | 2 | Planned |
| `phase-1/04-reports.md` | `apps/finance_reports` | TB, P&L, BS, GL, drill-down | I&E naming option for not-for-profit schools | 2 | Planned |
| `phase-1/06-golden-scenarios.md` | `tests/golden/` | Scenarios as executable tests | + 11 school scenarios | 2 | Planned |
| `docs/spec/02-nigerian-payments.md` (+ schema) | `apps/payments_ng`, `db/sql/pay.sql` | 8 tables, 9 triggers (t0–t8), unambiguous-only matching, exceptions | Open items = fee invoices + wallet top-ups; virtual account per student | 2 | Planned |
| `docs/spec/03-analytics-bi.md` | `apps/analytics`, `apps/metrics` | Star schema, governed metrics layer, "not enough data" rule | School facts/metrics (METRICS_CATALOGUE) | 8 | Planned |
| Build prompt §3.2 (AP), §3.4 (inventory), §3.5 (assets), §3.10 (budgets) | `apps/procurement`, `apps/inventory`, `apps/assets`, `apps/budgets` | Specs, 3-way match, costing (no LIFO under IFRS), depreciation | School scope | 7 | Planned |
| `docs/permission-matrix.md` | `docs/PERMISSIONS.md` | Matrix-to-tests approach | School roles | 0 | Done (doc) |

**AccrualPlus open items inherited:**
- The NG chart of accounts still needs an accountant's sign-off.
- `CREATE ROLE` and the required extensions must be verified on the real managed PostgreSQL.
- RPO/RTO need a drill.
- There's no penetration test yet.

## 2. From AdhereHR Cloud

| Source (`supabase/migrations`, `functions/src`) | Target app | Tables / logic | Changes for schools | Phase | Status |
|---|---|---|---|---|---|
| `0003_employees_org`, `0028_employee_site_class_shift_fields` | `hr_core` | shifts, sites, employees, holidays | site = campus; add TRCN, category, safeguarding flag; holidays move to `calendar` | 4 | Planned |
| `0004_core_settings`, `0025_dashboard_settings`, `0027_nav_module_settings` | `access`, `school_setup` | settings, dashboards, module visibility | Per role and per staff member | 1/4 | Planned |
| `0024_roles` + `functions/src/rbac.ts` | `access` | custom_roles, role/permission checks (`org_owner`, `admin`, `hr_manager`, `accountant`, `manager`, `employee`) | Expanded to school roles (PERMISSIONS.md) | 1 | Planned |
| `0005_payroll` | `payroll` | pay_heads, tax_rules, exemption_rules, provident_fund_rules, nhf_rules, nhis_rules, cra_rules, overtime_rules, payroll_periods, employee_pay_components, payroll, payroll_vouchers | School allowances (house-parent, boarding duty, exam marking); payroll journal posts via ledger | 4 | Planned |
| `0006_leave` | `leave` | leave_rules, leave_records, employee_leave_balances | Auto-request substitute in timetable | 4 | Planned |
| `0007_attendance_gps`, `0029_attendance_checkout_selfie` + `geo.ts` | `staff_attendance` | attendance, employee_locations, geofence, check-out selfie | Campus geofences; biometric device feed; QR at gate | 4 | Planned |
| `0017_errands` | `errands` | errands (departure, ETA, arrival) | Bank runs, ministry visits, market purchases | 4 | Planned |
| `0008_loans_claims`, `0031_loans_term_interest` | `loans_claims` | loans, loan_deductions, claims | Deductions through payroll; claims post via AP | 4 | Planned |
| `0009_documents_tax` | `hr_core.documents` | documents, tax_declarations | Vetting docs (police clearance) are R-class encrypted | 4 | Planned |
| `0010_inventory`, `0036_inventory_procurement_upgrade` | `inventory` | categories, items, issuances, adjustments, stock counts, transfers | Merged with AccrualPlus costing rules; uniforms/books/tuck shop | 7 | Planned |
| `0011_procurement` | `procurement` | vendors, requisitions, POs, GRNs, vendor_invoices | 3-way match and approvals from AccrualPlus spec | 7 | Planned |
| `0037_petty_cash` | `banking.petty_cash` | categories, floats, disbursements, replenishments, reconciliations | Posts to ledger | 7 | Planned |
| `0018_tasks`, `0019_meetings` | `tasks_meetings` | tasks, meetings, meeting_participants | PTA and departmental meetings, minutes | 4 | Planned |
| `0020_performance_compliance` | `performance` | kpis, performance_reviews, review_scores, compliance_items, employee_compliance_records | Lesson observation forms; TRCN and safeguarding compliance items | 4 | Planned |
| `0021_hiring`, `0030_hiring_internal_applicants_resumes` + `ai.ts` | `hiring` | job_postings, candidates, candidate_applications, interviews; AI CV review | Advisory only; links to internal staff jobs board | 4 | Planned |
| `0022_onboarding` | `onboarding` | checklist items, cases, case items | **Vetting gate** blocks student-facing access | 4 | Planned |
| `0023_offboarding` | `offboarding` | checklist items, cases, case items | Clearance from bursary/library/stores/hostel; auto-revoke access | 4 | Planned |
| `0026`, `0032`, `0033` invitations + `otp.ts` | `identity.invitations` | OTP invitations linked to employee records | Also used for guardian onboarding (school-verified) | 1 | Planned |
| `0034_org_sso_restrictions` | `identity.sso` | Per-org SSO enforcement | Google Workspace / Microsoft Entra for Education | 1 | Planned |
| `0012_system` | `notifications`, `access.approvals` | activity_logs, approvals, notifications | Activity logs replaced by hash-chained audit | 1 | Planned |
| `0015_trial_reminders`, `0016_billing` + `plans.ts` (module gating by plan) | `billing_saas`, `platform_admin` | Trial lifecycle, plan gates, Paystack billing | Per-student-per-term pricing; Monnify/OPay adapters | 1 | Planned |
| `0013_force_rls` | all | FORCE RLS everywhere | Same | 1 | Planned |
| `0035_jira_integration` | (optional) `integrations` | Jira connector pattern | Only if a school wants IT ticket sync | Later | Not planned |
