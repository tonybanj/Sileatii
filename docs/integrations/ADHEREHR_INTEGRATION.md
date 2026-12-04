# AdhereHR Integration — HR, payroll, procurement, inventory and petty cash

**Decision:** ADR-0024 (product owner, 2026-12-04). Sileatii **adopts the full AdhereHR solution** for staff and back-office work by **integrating the running AdhereHR product**, not by rewriting it in Django. Both are 247mobileNG products. AdhereHR keeps its own codebase, releases and roadmap; Sileatii consumes it through a defined contract.

## 1. What each system owns

| Area | System of record | Notes |
|---|---|---|
| Staff records (bio, contracts, documents, next of kin, bank details) | **AdhereHR** | Sileatii keeps a read-only **staff projection** (no bank or ID numbers) |
| Sites | **AdhereHR** | AdhereHR site = Sileatii campus (mapped 1:1 at provisioning) |
| Staff attendance (GPS, selfie, shifts, overtime), errands | **AdhereHR** | Sileatii gate scans of staff are sent to AdhereHR as attendance events |
| Leave | **AdhereHR** | An approved leave event triggers a Sileatii timetable substitution request |
| Payroll (PAYE, pension, NHF, NHIS, CRA, overtime, loans, claims, vouchers) | **AdhereHR** | Posts a **summarised payroll journal** to the Sileatii ledger (§5) |
| Hiring, onboarding, offboarding, performance, KPIs, compliance items | **AdhereHR** | School items (TRCN, police clearance, safeguarding training, references) are **compliance item types** in AdhereHR |
| Vendors, requisitions, RFQs, POs, GRNs, vendor invoices, 3-way match, supplier scorecard | **AdhereHR** | A "ready for payment" PO creates an AP bill journal in Sileatii (§5) |
| Inventory and stores (per-site stock, weighted average, transfers, counts) | **AdhereHR** | Uniform/book/tuck-shop **sales to parents** happen in Sileatii and issue stock through the AdhereHR API |
| Petty cash | **AdhereHR** | Reconciliations post to the Sileatii ledger |
| Tasks and meetings | **AdhereHR** | PTA meetings stay in Sileatii (parents are not AdhereHR users) |
| **General ledger, fees, parent payments, wallets, virtual accounts, bank reconciliation, financial statements** | **Sileatii** | Ported from AccrualPlus (Phase 2). AdhereHR has no general ledger in its migrations (0001–0037), and the school's core money is child-linked, so it stays in Sileatii |
| Students, parents, academics, boarding, welfare, safeguarding, gate codes | **Sileatii** | **No child data is ever sent to AdhereHR** |
| Teacher-specific: subjects taught, classes, timetable, lesson notes, lesson observations, cover history | **Sileatii** | Linked to the staff projection by `adherehr_employee_id` |
| **Safeguarding vetting gate** (may this person access students?) | Decided in **Sileatii**, from AdhereHR compliance status | Fail closed: if the sync is stale for more than 24h, new staff stay blocked |

## 2. Tenancy and provisioning
- Each Sileatii tenant (school group) gets **one AdhereHR organisation** on a dedicated **"Sileatii edition" plan** (all school-relevant modules; billed inside the Sileatii subscription).
- Provisioning is driven by the Sileatii Super Admin console:
  1. Create the AdhereHR org through the AdhereHR provisioning API.
  2. Map campuses to sites.
  3. Seed school compliance item types and school roles.
  4. Store the link `tenancy.adherehr_link(tenant_id, adherehr_org_id, region, status)`.
- **Deployment parity:**
  - Shared cloud Sileatii ↔ AdhereHR Cloud.
  - Dedicated or on-prem Sileatii ↔ a dedicated AdhereHR instance (AdhereHR's "storage location" choice).
  - Both must sit in the same data region.

## 3. Identity (single sign-on)
- **Sileatii is the identity provider for school staff:** an OpenID Connect provider in the `identity` app (Phase 1 Step 2).
- AdhereHR trusts it as an external SSO provider (extends AdhereHR `0034_org_sso_restrictions` beyond Google/Microsoft).
- A staff member signs in once to Sileatii. Opening "Staff & HR" goes to AdhereHR with no second login, and MFA is satisfied by the Sileatii session (the `amr`/`acr` claims are passed).
- Roles are mapped at sign-in:

| Sileatii role | AdhereHR role |
|---|---|
| Proprietor | org_owner |
| Principal, VP Admin | admin |
| HR Manager | hr_manager |
| Bursar, Accountant | accountant |
| HOD | manager |
| Teacher and other staff | employee |

  Procurement and Configuration visibility follows AdhereHR's per-employee toggle rules.
- Offboarding in AdhereHR revokes Sileatii access within 5 minutes (event, plus a nightly sweep).

## 4. Data sync (events + API)
**AdhereHR → Sileatii (signed webhooks, at-least-once, idempotent by event ID):**

| Event | Sileatii action |
|---|---|
| `employee.created/updated` | Upsert the staff projection: name, photo, staff no., site→campus, category, status, shift |
| `employee.exited` | Revoke access, end class and hostel assignments, flag the cover need |
| `compliance.updated` | Recompute the vetting gate and TRCN expiry |
| `leave.approved/cancelled` | Create or cancel a substitution request in the timetable |
| `attendance.daily_summary` | Feed staff punctuality metric S14 |
| `payroll.run_approved` | Receive the payroll journal payload → post (§5) |
| `po.ready_for_payment`, `vendor_payment.made` | Receive the AP bill or payment payload → post (§5) |
| `petty_cash.reconciled` | Receive the payload → post |
| `inventory.stock_low` | Show on the school dashboards |

**Sileatii → AdhereHR (service API with per-tenant credentials):**
- staff gate scans as attendance events;
- stock issue for parent sales (uniforms, books);
- requisition creation from school departments (optional);
- school calendar holidays (pushed to AdhereHR holidays so leave and payroll respect them).

**Reliability:**
- Inbound webhooks are stored raw, verified (HMAC) and processed through the outbox, using the same pattern as payment webhooks.
- A nightly reconciliation job compares the staff list and the posted journals on both sides and raises exceptions.

## 5. Accounting contract (AdhereHR → Sileatii ledger)
Uses the AccrualPlus §3.6 "external payroll posts summarised journals" contract.
- **Payload:** source system, source document type and ID, period, entry date, currency, lines (account role key such as `salaries_expense`, `paye_payable`, `pension_payable`, `nhf_payable`, `net_pay_clearing`, `loan_receivable`, `ap_trade`, `wht_payable`, `inventory`, `petty_cash`), amounts as **decimal strings**, dimensions (campus, department), and a document URL.
- **Account mapping:** account *roles* map to the school's chart of accounts in Sileatii (configured once by the bursar). AdhereHR never sees account codes.
- **Posting:** Sileatii builds a draft and posts it through `ledger.post_entry` (period locks, gap-free numbering and audit all apply). Payloads are idempotent on (source, document ID, version). A corrected payroll arrives as a new version, which **reverses and reposts**.
- **Amount precision:** AdhereHR stores `numeric(14,2)`. The payload must be decimal strings, and Sileatii refuses any payload whose lines don't balance exactly. AdhereHR should move its JavaScript `Number()` money arithmetic to decimal (work item W6).

## 6. Security
- Separate trust domains: a compromise of one system must not expose the other's data.
  - Service credentials are per tenant, scoped and rotated.
  - Webhooks are signed.
  - There's no shared database.
  - Each side's tenant isolation stays independent.
- AdhereHR receives **no student, parent or welfare data**: only staff identity, campus and calendar data.
- AdhereHR must meet Sileatii's bar for the shared users before go-live: an AdhereHR security review against THREAT_MODEL.md (tenant isolation, webhook signing, audit of payroll and bank-detail changes), and data residency in the same region.
- Bank-detail changes in AdhereHR must trigger an alert to the school Bursar in Sileatii (PERMISSIONS rule 6), delivered by `employee.bank_details_changed`.

## 7. Work items for the AdhereHR repo (tracked there, not built in Sileatii)
| # | Item | Needed by |
|---|---|---|
| W1 | Provisioning API (create org, sites, roles, compliance types) with platform credentials | Sileatii Phase 1 Step 4 |
| W2 | External OIDC SSO provider support + role mapping from claims | Sileatii Phase 1 Step 2 |
| W3 | Signed outbound webhooks for the events in §4, with replay | Phase 3 |
| W4 | Service API: attendance events in, stock issue, holidays in | Phase 3 |
| W5 | Journal export payloads for payroll, AP bills/payments, petty cash (§5) | Phase 2 exit |
| W6 | Decimal-safe money arithmetic (replace `Number()` in payroll and procurement match) | Phase 2 exit |
| W7 | School compliance item types: TRCN, police clearance, safeguarding training, references | Phase 3 |
| W8 | "Sileatii edition" plan and white-label "Staff & HR" entry point | Phase 1 Step 4 |
| W9 | Gate-pass code pattern documented, so Sileatii can port it (ADR-0023) | Phase 5 |

## 8. What this saves
In the master plan, Phase 4 (HR) and most of Phase 7's procurement, inventory and petty cash become **integration work** rather than porting about 20 modules. The cost is maintaining one integration contract and the W-items in AdhereHR, which also make AdhereHR more sellable on its own (SSO, webhooks, accounting exports).
