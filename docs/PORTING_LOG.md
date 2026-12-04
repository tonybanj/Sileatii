# Porting Log

What we reuse from **AccrualPlus** (`tonybanj/AccrualPlus`, parked 2026-11-13, Phase 0 + 1 built and green) and **AdhereHR Cloud** (`tonybanj/adherehr-cloud`), and how it changes in Django. We port **rules, schemas, invariants and tests**, not TypeScript code.

Status: **Planned** → In progress → Ported (tests green) → Verified (golden scenarios pass).

## 1. From AccrualPlus

| Source | Target (Django app / SQL) | What carries over | What changes | Phase | Status |
|---|---|---|---|---|---|
| `db/roles/00_roles.sql` | `db/roles/00_roles.sql` (edu_*) | Role set, no BYPASSRLS, NOLOGIN writers, per-role timeouts | Prefix `edu_`; add `edu_platform`, `edu_reporting_ro` | 1 | **Ported (tests green, 2026-12-04)** |
| `db/migrations/*foundation*, *tenant_context*, *row_level_security*` | `apps/tenancy`, `db/sql/ctx.sql` | Signed context functions, RLS policy templates, composite FKs | Called from Django middleware and Celery base task | 1 | **Ported (tests green, 2026-12-04)** |
| `db/migrations/*audit_log*`, `*audit_link_counterpart*` + `packages/audit-verify` | `apps/audit` + `db/sql/audit.sql` | Per-tenant hash chain, canonical v1, chain heads, WORM anchors | Verifier rewritten in Python; Django `audit.record()` service | 1 | **Ported (tests green, 2026-12-04)** |
| `*outbox_and_routing*` | `apps/core/outbox` | Outbox table, routing, relay with SKIP LOCKED | Relay is a Celery beat task | 1 | **Ported (tests green, 2026-12-04)** |
| `*identity*`, `*auth_and_grants*`, `*security_tables_no_runtime_read*` | `apps/identity`, `apps/access` | Session minting role, security tables unreadable at runtime, API keys hashed | Django auth backend over these tables; django-otp + WebAuthn | 1 | Planned |
| `*data_exports*` | `apps/files/exports` | Export job model, watermarking, audit | School-specific export types | 1 | Planned |
| `docs/architecture/01-tenancy.md` §7 (25 vectors) | `docs/THREAT_MODEL.md` §2 + leakage suite | Vectors and probes | Probe generator in pytest | 1 | **Ported (tests green, 2026-12-04)** |
| `apps/api/test/leakage`, `test/matrix` | `tests/leakage`, `tests/matrix` | Test approach: auto-generated per table / per permission | pytest parametrisation | 1 | **Ported (tests green, 2026-12-04)** |
| `phase-1/schema/ledger.sql` + tests | `db/sql/ledger.sql`, `apps/finance_ledger` | `post_entry` 11 checks, LG001–LG010, immutability guard, reversal at original rate, gap-free numbering, period balances, `check_balances` | Python service wrappers; errors → exceptions | 2 | **Ported (tests green, 2026-12-04)** |
| `phase-1/01-chart-of-accounts.md` + `db/reference/coa/NG.2026.1.json` (58 accounts, **draft**) | `apps/finance_ledger/fixtures/coa_NG_school.json` | NG base chart | **Add school accounts** (MASTER_PROMPT §5.2); accountant sign-off required | 2 | **Ported (tests green, 2026-12-04)** |
| `phase-1/02-periods-and-close.md` | `apps/finance_ledger` | Soft/hard locks, override with reason, year-end close | School fiscal year presets | 2 | **Ported (tests green, 2026-12-04)** |
| `phase-1/03-multi-currency.md`, ADR-0011 | `apps/finance_ledger/fx` | Rate on line, 7-day lookback, rounding account | CBN rate import job | 2 | **Ported (tests green, 2026-12-04)** |
| ADR-0012 dimensions | `ledger.dimensions` | JSONB validated map | School dimension set preloaded | 2 | **Ported (tests green, 2026-12-04)** |
| `phase-1/04-reports.md` | `apps/finance_reports` | TB, P&L, BS, GL, drill-down | I&E naming option for not-for-profit schools | 2 | Planned |
| `phase-1/06-golden-scenarios.md` | `tests/golden/` | Scenarios as executable tests | + 11 school scenarios | 2 | **Ported (tests green, 2026-12-04)** |
| `docs/spec/02-nigerian-payments.md` (+ schema) | `apps/payments_ng`, `db/sql/pay.sql` | 8 tables, 9 triggers (t0–t8), unambiguous-only matching, exceptions | Open items = fee invoices + wallet top-ups; virtual account per student | 2 | Planned |
| `docs/spec/03-analytics-bi.md` | `apps/analytics`, `apps/metrics` | Star schema, governed metrics layer, "not enough data" rule | School facts/metrics (METRICS_CATALOGUE) | 8 | Planned |
| Build prompt §3.2 (AP), §3.4 (inventory), §3.5 (assets), §3.10 (budgets) | `apps/procurement`, `apps/inventory`, `apps/assets`, `apps/budgets` | Specs, 3-way match, costing (no LIFO under IFRS), depreciation | School scope | 7 | Planned |
| `docs/permission-matrix.md` | `docs/PERMISSIONS.md` | Matrix-to-tests approach | School roles | 0 | Done (doc) |

**AccrualPlus open items inherited:**
- The NG chart of accounts still needs an accountant's sign-off.
- `CREATE ROLE` and the required extensions must be verified on the real managed PostgreSQL.
- RPO/RTO need a drill.
- There's no penetration test yet.

### Step 1 port notes (2026-12-04)
- **Roles:** the AccrualPlus set, renamed `edu_*`. `edu_platform` and `edu_reporting_ro` added. The firm-link concept (accounting firms acting for clients) is dropped; the school equivalent is the support grant (Phase 1 Step 4).
- **Signed context:** same HMAC design (settings + backend PID + transaction start). Functions live in schema `ctx`, owned by `edu_security`.
  - `enter_tenant` checks active membership of any kind (staff, parent, student, alumni) and tenant status `trial`/`active`/`grace`.
  - `enter_system` is limited to `edu_worker`/`edu_provisioner` and requires a reason.
  - Setting tenant variables without a signature is rejected as forged (LT002), not ignored.
- **Audit:** same per-tenant chain and canonical v1, without the `acting_firm_id`/`entity_id` fields. A tenant can append only to its own chain; the platform chain is deferred to Step 4.
  - Added `audit.verify_chain()` inside the database.
  - **The independent (non-database) verifier is still to do:** Python, Step 5.
- **Tests:** 204 pytest cases against real PostgreSQL 16, covering context forgery and refusals, role privileges, audit tamper detection, 9 tenant tables × 2 roles × 5 probes plus positive controls, completeness checks, and the Django layers. Mutation-checked by hand: an open policy, a writer-role grant, and RLS not forced are each caught.

### Phase 2 Step 1 port notes (2026-12-04)
- **`ledger.sql`:** ported in full as `db/sql/0006_ledger.sql`, with the same rules, error codes and functions.
- **Changes:**
  - `ledger.entities` (linked to a school) replaces `core.entities`.
  - Journal numbers come from `core.numbering_series` key `ledger.journal:<entity>`.
  - No firm snapshots.
  - Currencies are under RLS too: read-only reference data.
- **Additions:**
  - `ledger.create_fiscal_year()`.
  - An account `role_key`, so fees, payments and AdhereHR payroll post by meaning.
  - A period guard (hard lock reopens only to soft, which AccrualPlus documented but didn't enforce).
- **Tests:** `ledger_test.sql` (93 assertions, 11 groups) ported line by line to `tests/ledger/test_ledger_scenarios.py`, with the same figures and SQLSTATEs, running as `edu_worker` under RLS. Added 11 service tests and 10 ledger tables × 2 roles × 5 probes in the leakage suite.
- **Mutation-checked:** the same 8 mutations AccrualPlus used were applied to the ported DDL, and each was caught:
  1. Single-currency balance check off.
  2. Immutability guard dropped.
  3. Worker made a member of the writer role.
  4. Rate age widened.
  5. Control-account rule off.
  6. Entries policy opened.
  7. Shared rate preferred over the school's own.
  8. Rounding tolerance widened.
- **School chart:** `apps/finance_ledger/coa/NG-SCHOOL.2026.1.json`, 93 accounts built on NG.2026.1. **Draft** until the accountant signs off. `setup_books()` refuses a draft template unless explicitly allowed (demo and test books only).

## 2. From AdhereHR Cloud

> **Superseded by ADR-0024 (2026-12-04):** AdhereHR is **integrated**, not ported. The rows below now describe the AdhereHR capability each Sileatii feature relies on. Status "Planned" means "integration planned". The integration contract is `docs/integrations/ADHEREHR_INTEGRATION.md`.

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
| `0010_inventory`, `0036_inventory_procurement_upgrade` | `inventory` | **Adopted (ADR-0021)**, see §2a | IFRS costing (no LIFO); uniforms/books/tuck shop | 7 | Planned |
| `0011_procurement`, `0036` | `procurement` | **Adopted (ADR-0021)**, see §2a | AdhereHR is the primary source; AccrualPlus adds ledger posting, WHT, payment runs | 7 | Planned |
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

## 2a. Vendors, procurement & inventory (adopted from AdhereHR, ADR-0021; delivered by integration, ADR-0024)

The "Change" column is now a list of **requirements on AdhereHR or on the integration**: decimal money (W6), journal export (W5), and campus = site mapping.

| AdhereHR source | Sileatii target | Carry over as-is | Change |
|---|---|---|---|
| `vendors` | `procurement.vendor` | name, contact person, phone, email, address, tax ID (TIN), payment terms, status, soft delete | `bank_account_no` encrypted (R) with change re-verification and Bursar alert; add currency, WHT category, vetting status (for vendors working on campus) |
| `purchase_requisitions`, `requisition_items` | `procurement.requisition*` | statuses `pending → approved/rejected → converted`; only a pending requisition can be approved or rejected | amounts become `NUMERIC(20,6)` + currency; department becomes the school department plus a **budget check** against `budgets` |
| `rfqs`, `rfq_items`, `rfq_vendors`, `vendor_quotes` + `createRfq / addVendorQuote / compareRfqQuotes / awardRfq` | `procurement.rfq*` | multi-vendor RFQ, quote comparison (price, lead days, validity), award creates the PO | award above a threshold needs a second approver |
| `purchase_orders`, `po_items` | `procurement.purchase_order*` | statuses draft → issued → partially_received → received → invoiced → ready_for_payment → closed/cancelled; `match_status` pending/matched/flagged/overridden; `po_number` unique per tenant; delivery site and expected date; line → inventory item | `po_number` from `core.numbering_series`; delivery site becomes campus; issuing restricted to Proprietor/Principal/Bursar (AdhereHR: owner/admin/hr_manager) |
| `goods_received_notes`, `grn_items` | `procurement.grn*` | received date, receiver, on-time flag, line quantities, link to inventory item (stock in at weighted average) | received at a campus store; storekeeper role |
| `vendor_invoices` + `runMatch_` | `procurement.vendor_invoice` + `match()` service | **3-way match rule:** each PO line's received quantity equals the ordered quantity, and invoice amount equals PO total → `matched` / `ready_for_payment`, else `flagged` / `invoiced`; re-run when an invoice or GRN changes | Decimal arithmetic; tenant-configurable tolerances; allow several invoices per PO (AdhereHR allows one) behind a setting; duplicate-invoice detection (same vendor + number, or same amount and date) |
| `overridePoMatch` | `procurement.services.override_match` | only flagged POs; reason required | allowed roles: Bursar/Accountant; **not the invoice recorder**; audited |
| `reviewPurchaseOrder` (AI) | `ai_assist.procurement_review` | advisory notes stored on the PO; never changes status | logged as an AI suggestion; tenant opt-in |
| `getSupplierScorecard` | `procurement.selectors.scorecard` | deliveries, on-time %, fill rate | shown on the vendor page and dashboard |
| (none in AdhereHR) | `procurement → finance_ledger` | — | **New:** a ready-for-payment PO creates an AP bill → posting job (Dr expense/inventory, Cr payables, WHT payable); payment run (NIBSS file) → posting; from AccrualPlus §3.2 |
| `inventory_*` (0010, 0036) | `inventory` | categories (linked), items, **per-site stock levels**, weighted-average cost, adjustments/write-offs with approval (reasons: damage, theft, expiry, sample, found, correction, other), transfers between sites, blind stock counts, serial tracking, reorder suggestions counting what's on order | site becomes campus store; stock movements post to the ledger (inventory, COGS for uniform/book sales) |
| `0037_petty_cash` | `banking.petty_cash` | floats, disbursements, replenishment requests, reconciliations | posts to the ledger |

**Port test plan:**
- Port AdhereHR's procurement tests where they exist, and add golden scenarios:
  1. Requisition → RFQ → award → PO → partial GRN → final GRN → invoice matched → bill posted → paid.
  2. Invoice over the PO total, flagged, then override by a different user.
  3. Duplicate invoice refused.
  4. Write-off needs approval.
  5. Campus transfer keeps the cost.

## 2b. Pending ports
| Item | Source | Status |
|---|---|---|
| Gate-pass code pattern (ADR-0023) | AdhereHR, being built now; not in `adherehr-cloud` as of 2026-12-04 (latest migration 0037) | **Waiting for the source**; minimum rules in ADR-0023 apply meanwhile |
