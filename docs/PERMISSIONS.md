# Permissions Matrix

Legend: **C** create · **R** read · **U** update · **A** approve/publish · **X** export · **—** none.
**own** = only records they are linked to (my class, my hostel, my child, myself). **agg** = aggregate counts only. **BG** = break-glass (reason required, instant alert, audited).

Permission codes are `module.resource.action` (e.g. `fees.invoice.approve`). Tenants can build custom roles from these codes (AdhereHR `0024_roles` pattern), but a custom role can **never** gain the RC-data or platform permissions reserved below. In Phase 1 this matrix becomes `docs/permissions.yaml` and generates the allowed/forbidden test suite.

## 1. Platform roles (admin.domain only)

| Resource | Super Admin | Platform Ops | Support Agent | Billing | Security Analyst | Auditor |
|---|---|---|---|---|---|---|
| Tenants (metadata, status) | CRUA | RU | R | R | R | R |
| Plans, feature flags | CRUA | R | R | RU | — | R |
| SaaS invoices & payments | R | — | — | CRUA X | — | R |
| Platform KPIs & infographics | R X | R | agg | R | agg | R |
| System health, queues, webhooks replay | R | RUA | R | — | R | R |
| Security events, OpenSCAP, audit-chain status | R | R | — | — | RUA X | R |
| Support grant usage (enter a tenant) | only with active school grant | only with active school grant | only with active school grant | — | — | — |
| Tenant child-level data | **— (never)** | — | — | — | — | — |
| Tenant export / offboarding | A (two-person rule) | C | — | — | R | R |

## 2. School roles: core areas

| Resource | Proprietor | Principal | VP Acad. | VP Admin | Bursar | Accountant | Cashier | HR Mgr | Registrar | HOD | Teacher | Form Tutor | House Parent | Nurse | Counsellor | DSL | Security | Maint. Mgr | Storekeeper | IT Admin | Parent | Student |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| School setup & calendar | RUA | RUA | RU | RU | R | R | R | R | RU | R | R | R | R | R | R | R | R | R | R | RU | R (public) | R (public) |
| Students (bio, enrolment) | R | RU | R | RU | R | R | R (name, balance) | — | CRUA X | R own dept | R own | RU own | R own hostel | R own (clinic) | R own cases | R | R (photo for pickup) | — | — | — | R own child | R self |
| Guardians & pickup rights | R | RUA | — | RU | R | — | — | — | CRU | — | — | R own | R own | — | — | R | R (verify) | — | — | — | R/U own (request) | — |
| Student attendance | R | R X | R | R | — | — | — | — | R | R dept | CRU own | CRU own | CRU own hostel | — | R own | R | — | — | — | — | R own child | R self |
| Scores & results | R | RA X | RA | R | — | — | — | — | R | RUA dept | CRU own subject | R own | R own | — | — | — | — | — | — | — | R own child (published) | R self (published) |
| Report card release / withhold | R | A | A | — | R (fee flag) | — | — | — | R | — | — | — | — | — | — | — | — | — | — | — | R | R |
| Timetable | R | RA | CRUA | R | — | — | — | R | R | RU dept | R own | R | R | — | — | — | — | — | — | — | R child | R self |
| Boarding: rooms, roll call | R | R | — | RUA | — | — | — | — | R | — | — | — | CRU own hostel | R | — | R | R | — | — | — | R own child | R self |
| Exeat | R | A | — | A | — | — | — | — | — | — | — | — | C, A (1st) own hostel | — | — | R | R (scan) | — | — | — | C, A (OTP) own child | C (request) |
| Gate & visitors | R | R | — | R | — | — | — | — | — | — | — | — | R | — | — | R | CRU | — | — | — | — | — |
| Incidents & emergency mode | R | CRUA | R | CRUA | — | — | — | — | — | — | C | C | C | C | C | R | CRU | C | — | — | — | — |
| Clinic (clinical detail, RC) | — | BG | — | — | — | — | — | — | — | — | — | — | — | CRU | — | BG | — | — | — | — | R summary own child | — |
| Allergy flag label | R | R | — | R | — | — | — | — | R | — | R own | R own | R own | CRU | — | R | — | — | R (kitchen view) | — | R own child | R self |
| Counselling notes (RC) | — | — | — | — | — | — | — | — | — | — | — | — | — | — | CRU own | BG | — | — | — | — | — | — |
| Safeguarding cases (RC) | — | BG | — | — | — | — | — | — | — | — | C (raise concern only) | C | C | C | C | CRUA X | C | C | C | — | — | — |
| Anonymous reports | — | — | — | — | — | — | — | — | — | — | — | — | — | — | R (triaged) | CRUA | — | — | — | — | — | C |
| Behaviour & discipline | R | RUA | R | RUA | — | — | — | — | R | R dept | C own | CRU own | CRU own | — | R | R | C | — | — | — | R own child | R self |
| Activities, clubs, excursions | R | RA | RA | RA | R (fees) | — | — | — | R | CRU | CRU own club | R | R | R | — | — | — | — | — | — | R + consent own child | R self, C (join) |
| Careers & alumni | R | R | R | R | — | — | — | — | R | — | R | R | — | — | CRU | — | — | — | — | — | R own child | CRU self |

## 3. School roles: finance & people (maker-checker enforced)

| Resource | Proprietor | Principal | Bursar | Accountant | Cashier | HR Mgr | Payroll Officer | Storekeeper | Dept head | Staff (self) | Parent | Auditor (time-boxed) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Chart of accounts, periods | R | R | RUA | CRU | — | — | — | — | — | — | — | R |
| Manual journals | R | — | A | C (draft) | — | — | — | — | — | — | — | R X |
| Fee structures & discounts | A | A | CRU | R | R | — | — | — | — | — | R (own child's) | R |
| Fee invoices | R X | R | CRUA X | CRU | R | — | — | — | — | — | R own child | R X |
| Receipts (cash/POS) | R | R | RA | R | C | — | — | — | — | — | R own child | R X |
| Refunds & write-offs | A (> threshold) | A | C | C | — | — | — | — | — | — | request own | R |
| Payment exceptions queue | R | — | RUA | RU | — | — | — | — | — | — | — | R |
| Bank reconciliation | R | — | A | CRU | — | — | — | — | — | — | — | R X |
| Requisitions / POs | A (> threshold) | A | A | CR | — | — | — | CR | CR | C (request) | — | R |
| Vendor payments | A (> threshold) | — | A | C | — | — | — | — | — | — | — | R X |
| Inventory & stores | R | R | R | R | — | — | — | CRU | R | — | — | R |
| Wallet (top-up, limits) | R agg | R agg | R | R | — | — | — | R (tuck shop sales) | — | — | CRU own child | R |
| Financial statements & dashboards | R X | R | R X | R X | — | — | — | — | R own budget | — | — | R X |
| Staff records | R | R | — | — | — | CRUA X | R (pay fields) | — | R own dept | R/U own (request) | — | R |
| Staff bank details (R) | — | — | — | — | — | RU | R | — | — | RU own (verified) | — | — |
| Payroll run | A (final) | R | A | R | — | C | CRU | — | — | R own payslip | — | R X |
| Leave | R | A | — | — | — | CRUA | R | — | A own dept | CR own | — | R |
| Loans & claims | R | A | A (pay) | R | — | CRU | R | — | A own dept | CR own | — | R |
| Hiring & onboarding | R | A | — | — | — | CRUA | — | — | CRU own dept | apply internal | — | R |
| Vetting gate (student access) | R | A | — | — | — | CRU | — | — | — | — | — | R |
| Performance reviews | R | RA | — | — | — | CRUA | — | — | CRU own dept | R own | — | R |

## 4. Segregation-of-duties rules (enforced in services + tests)
1. Whoever creates a journal, refund, write-off, vendor payment or payroll run **cannot approve it**.
2. Discounts outside the fee policy need a second approver from a different role.
3. Amount thresholds (configurable per tenant) escalate approval: e.g. refunds > ₦500,000 need the Proprietor.
4. A cashier cannot void a receipt after the day's cash-up; voids need Bursar approval with a reason.
5. **Procurement (from AdhereHR):** only Proprietor, Principal or Bursar can *issue* a PO. Only Bursar or Accountant can override a flagged 3-way match, and never the person who recorded the invoice.
6. Changes to bank details (staff **and vendors**) require re-verification (OTP to the staff member's existing phone) and HR approval, and they trigger an alert to the Bursar (a classic payroll-fraud path).
7. Score changes after publication only via a `score_amendment` approved by HOD + Principal.
8. Safeguarding records cannot be read by anyone named in the concern (enforced by a policy on involved-parties).
9. Break-glass access expires after 1 hour, alerts DSL + Principal, and appears in the weekly access review.
