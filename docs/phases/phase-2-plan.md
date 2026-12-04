# Phase 2 Plan — Ledger & money

**Go-ahead:** product owner, 2026-12-04 ("next phase"). An accountant is reviewing the school chart of accounts; until signed off, the template stays marked `draft` and no real school's books may use it.

**Goal:** the school's books, ported from AccrualPlus, with fees and Nigerian payments on top. Every naira a parent pays ends up in a balanced, immutable, audited journal, matched to the right invoice, or in an exceptions queue for a person to resolve.

## Steps

| Step | Scope | Source | Exit check |
|---|---|---|---|
| **1. Ledger engine** ✅ done 2026-12-04 | Accounting entities, currencies, FX rates, chart of accounts, fiscal years and periods (incl. 13th closing period), dimensions, journal entries and lines, period balances, `post_entry` (11 checks), `reverse_entry`, `revalue`, trial balance, general ledger, `check_balances`; Django services (set up books from a template, draft/post/reverse, lock periods, close year) with audit | AccrualPlus `phase-1/schema/ledger.sql`, ADR-0009–0012, `ledger_test.sql` | All 11 AccrualPlus scenario groups ported to pytest and green; leakage suite covers every ledger table |
| **2. Fees (AR)** | Fee items, fee structures (session/term/class/day-vs-boarder/new-vs-returning), discounts and penalties as rules, term invoicing, credit notes, refunds (maker-checker), payment plans, statements, ageing | MASTER_PROMPT §5.3, AccrualPlus §3.1 | School golden scenarios 1–6 (§5.4) |
| **3. Nigerian payments** | `pay.*` tables and triggers t0–t8 (signature-verified webhooks stored raw, normalised, matched only when unambiguous, exceptions); virtual account per student; settlement and bank-line matching; posting via outbox | AccrualPlus `spec/02-nigerian-payments.md` | Payment scenarios incl. cross-tenant reference (exception), ambiguous amount, overpayment, reversal |
| **4. Receipts, wallet, banking** | Receipts with verification QR/code, student wallet (custodial liability), bank statement import and reconciliation, petty-cash journals from AdhereHR (contract only) | MASTER_PROMPT §5.3; ADHEREHR_INTEGRATION §5 | Golden scenarios 7–11 |
| **5. Reports & close** | Trial balance, I&E, balance sheet, cash flow, debtors ageing, collection by class, period-end checklist; bursar dashboard metrics S03–S12 | AccrualPlus `04-reports.md`; METRICS_CATALOGUE | Reports agree to `check_balances`; accountant walkthrough (C-scenarios) |

## Step 1 detail

**Ported as-is:** the five rules ledger.sql makes impossible to break, all three guards, `rate()` (7-day look-back, tenant rate wins, inverse), `round_money`, `post_entry`, `reverse_entry`, `revalue`, `trial_balance`, `general_ledger`, `check_balances`.

**Changed for Sileatii:**
- Role names (`edu_ledger_writer`).
- `ctx.*` instead of `app.*`.
- An accounting entity table in `ledger.entities`, linked to a school.
- Journal numbers from the `core.numbering_series` key `ledger.journal:<entity>`.
- No firm snapshots.
- A guard so a hard-locked period can only be reopened to soft-locked, never straight to open (AccrualPlus 02-periods §3 states this rule; it's now enforced in the database).

**Added:**
- `ledger.create_fiscal_year()` (12 months + closing period).
- A school chart of accounts template (`NG-SCHOOL.2026.1`, draft).
- Django services with audit.
- A year-end close service.

**Risks:**
- The writer role's narrow grants on core tables.
- Trigger order (guard before touch).
- The leakage suite's insert probes meeting a guard before RLS. Both refusals count, and the test lists which one each table expects.
