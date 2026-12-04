# Entity-Relationship Design (core entities)

Conventions (apply to every table unless stated):
- `id UUID` (v7) primary key.
- `tenant_id UUID NOT NULL` on every tenant-owned table, with composite FK `(tenant_id, x_id) → x(tenant_id, id)` so a row can never point into another tenant (AccrualPlus pattern).
- `school_id` where data belongs to one school in a group.
- `created_at`, `created_by`, `updated_at`, `updated_by`, `version` (optimistic locking).
- Soft delete only where retention policy allows; finance, exams, audit and safeguarding are never deleted.
- RLS policy template `tenant_isolation` on all of the above; extra policies for Restricted tables (see DATA_DICTIONARY).

Schemas: `core`, `ctx`, `audit`, `tenancy`, `identity`, `school`, `academic`, `exam`, `boarding`, `ops`, `ledger`, `fees`, `pay`, `ap`, `inv`, `asset`, `hr`, `payroll`, `care`, `careers`, `comms`, `analytics`, `platform`.

## 1. Tenancy, identity, access

```mermaid
erDiagram
  TENANT ||--o{ SCHOOL : owns
  TENANT ||--o{ SUBSCRIPTION : has
  PLAN ||--o{ SUBSCRIPTION : priced_by
  SCHOOL ||--o{ CAMPUS : has
  SCHOOL ||--o{ SECTION : has
  USER ||--o{ MEMBERSHIP : holds
  TENANT ||--o{ MEMBERSHIP : grants
  MEMBERSHIP ||--o{ ROLE_ASSIGNMENT : has
  ROLE ||--o{ ROLE_ASSIGNMENT : used_in
  ROLE ||--o{ ROLE_PERMISSION : grants
  USER ||--o{ MFA_DEVICE : registers
  USER ||--o{ SESSION : opens
  TENANT ||--o{ SUPPORT_GRANT : issues
  TENANT {
    uuid id
    text name
    text slug
    text isolation_tier "shared|dedicated|onprem"
    text data_region
    text status "trial|active|grace|suspended|offboarded"
    date trial_ends_on
  }
  SCHOOL {
    uuid id
    uuid tenant_id
    text name
    text type "day|boarding|mixed"
    text curriculum "NG|British|American|IB|mixed"
    jsonb branding
  }
  USER {
    uuid id
    citext email
    text phone_e164
    text password_hash "argon2id"
    bool is_platform_staff
  }
  MEMBERSHIP {
    uuid id
    uuid tenant_id
    uuid user_id
    uuid school_id
    text kind "staff|parent|student|alumni"
    text status
  }
  SUPPORT_GRANT {
    uuid id
    uuid tenant_id
    uuid granted_by
    uuid platform_user_id
    text reason_code
    timestamptz expires_at
  }
```

## 2. Academic structure, students, guardians

```mermaid
erDiagram
  SCHOOL ||--o{ SESSION_YEAR : runs
  SESSION_YEAR ||--o{ TERM : contains
  TERM ||--o{ CALENDAR_EVENT : schedules
  SECTION ||--o{ CLASS_LEVEL : has
  CLASS_LEVEL ||--o{ CLASS_ARM : split_into
  CLASS_ARM ||--o{ ENROLMENT : holds
  STUDENT ||--o{ ENROLMENT : enrolled_as
  TERM ||--o{ ENROLMENT : for
  STUDENT ||--o{ GUARDIAN_LINK : has
  GUARDIAN ||--o{ GUARDIAN_LINK : linked
  STUDENT ||--o{ BOARDING_STATUS : history
  SCHOOL ||--o{ HOUSE : has
  STUDENT }o--|| HOUSE : belongs
  SUBJECT ||--o{ CLASS_SUBJECT : offered
  CLASS_ARM ||--o{ CLASS_SUBJECT : timetables
  STAFF ||--o{ CLASS_SUBJECT : teaches
  TERM {
    uuid id
    text name "First|Second|Third"
    date starts_on
    date mid_term_from
    date mid_term_to
    date closes_on
    date boarders_resume_on
    date resumes_on
  }
  CALENDAR_EVENT {
    uuid id
    text kind "holiday|exam|pta|visiting_day|exeat_weekend|event"
    text source "federal|state|religious|school"
    date starts_on
    date ends_on
  }
  STUDENT {
    uuid id
    text admission_no
    text first_name
    text last_name
    date date_of_birth "Restricted"
    text gender
    text status "applicant|active|suspended|withdrawn|graduated"
    uuid photo_file_id
  }
  GUARDIAN_LINK {
    uuid student_id
    uuid guardian_id
    text relationship
    bool is_primary
    bool can_pickup
    bool fee_payer
    bool verified_by_school
  }
  BOARDING_STATUS {
    uuid student_id
    text status "day|boarder|weekly_boarder"
    date effective_from
  }
```

## 3. Boarding, attendance, security

```mermaid
erDiagram
  CAMPUS ||--o{ HOSTEL : has
  HOSTEL ||--o{ ROOM : has
  ROOM ||--o{ BED : has
  BED ||--o{ BED_ALLOCATION : assigned
  STUDENT ||--o{ BED_ALLOCATION : sleeps
  HOSTEL ||--o{ ROLL_CALL : runs
  ROLL_CALL ||--o{ ROLL_MARK : records
  STUDENT ||--o{ EXEAT : requests
  EXEAT ||--o{ EXEAT_APPROVAL : approved_by
  EXEAT ||--o{ GATE_EVENT : scanned
  STUDENT ||--o{ ATTENDANCE_MARK : marked
  CAMPUS ||--o{ GATE_EVENT : logs
  CAMPUS ||--o{ VISITOR_VISIT : receives
  CAMPUS ||--o{ INCIDENT : reports
  DEVICE ||--o{ OFFLINE_EVENT : submits
  EXEAT {
    uuid id
    uuid student_id
    text reason
    timestamptz leave_at
    timestamptz return_by
    uuid pickup_guardian_id
    text status "requested|approved|out|returned|overdue|cancelled"
    text qr_token_hash
  }
  GATE_EVENT {
    uuid id
    text subject_type "student|staff|visitor|vehicle"
    uuid subject_id
    text direction "in|out"
    timestamptz at
    uuid device_id
  }
  OFFLINE_EVENT {
    uuid device_id
    bigint seq
    text type
    jsonb payload
    timestamptz client_at
    text status "applied|duplicate|exception"
  }
```

## 4. Exams and results

```mermaid
erDiagram
  TERM ||--o{ ASSESSMENT_SCHEME : uses
  ASSESSMENT_SCHEME ||--o{ ASSESSMENT_COMPONENT : "CA1, CA2, Exam"
  CLASS_SUBJECT ||--o{ SCORE_SHEET : graded_in
  SCORE_SHEET ||--o{ SCORE : contains
  STUDENT ||--o{ SCORE : earns
  SCORE ||--o{ SCORE_AMENDMENT : corrected_by
  TERM ||--o{ RESULT : computes
  STUDENT ||--o{ RESULT : receives
  RESULT ||--|| REPORT_CARD : rendered_as
  QUESTION_BANK ||--o{ QUESTION : holds
  CBT_EXAM ||--o{ CBT_ATTEMPT : taken_as
  SCORE_SHEET {
    uuid id
    text status "open|submitted|moderated|approved|published"
    date locks_on
  }
  REPORT_CARD {
    uuid id
    uuid file_id
    text verify_token_hash
    bool withheld_for_fees
  }
```

## 5. Finance (ported from AccrualPlus)

```mermaid
erDiagram
  ENTITY ||--o{ ACCOUNT : chart
  ENTITY ||--o{ PERIOD : fiscal
  JOURNAL_ENTRY ||--|{ JOURNAL_LINE : has
  ACCOUNT ||--o{ JOURNAL_LINE : posted_to
  PERIOD ||--o{ JOURNAL_ENTRY : dated_in
  ACCOUNT ||--o{ PERIOD_BALANCE : summarised
  FEE_STRUCTURE ||--o{ FEE_ITEM : lists
  STUDENT ||--o{ FEE_INVOICE : billed
  FEE_INVOICE ||--|{ FEE_INVOICE_LINE : has
  FEE_INVOICE ||--o| OPEN_ITEM : awaits_money
  STUDENT ||--o| VIRTUAL_ACCOUNT : pays_into
  PAY_CONNECTION ||--o{ WEBHOOK_EVENT : receives
  WEBHOOK_EVENT ||--o{ PROVIDER_TXN : normalised_to
  PROVIDER_TXN ||--o{ MATCH : settles
  OPEN_ITEM ||--o{ MATCH : settled_by
  PAY_CONNECTION ||--o{ PAY_EXCEPTION : raises
  STUDENT ||--o| WALLET : owns
  WALLET ||--o{ WALLET_TXN : moves
  ENTITY {
    uuid id
    uuid school_id
    char base_currency
    text framework "IFRS_SME|IFRS"
  }
  JOURNAL_ENTRY {
    uuid id
    text number "gap-free"
    date entry_date
    text kind
    text source_type
    uuid source_id
    text status "draft|posted|void"
    uuid reverses_entry_id
  }
  JOURNAL_LINE {
    uuid entry_id
    int line_no
    uuid account_id
    char currency_code
    numeric debit
    numeric credit
    numeric fx_rate
    numeric base_debit
    numeric base_credit
    jsonb dimensions
  }
  FEE_INVOICE {
    uuid id
    text number
    uuid student_id
    uuid term_id
    numeric total
    numeric settled
    text status "draft|issued|part_paid|paid|credited|written_off"
  }
  WALLET_TXN {
    uuid id
    text kind "topup|spend|refund|reversal"
    numeric amount
    uuid device_id
  }
```

AP (requisition → PO → GRN → vendor invoice → payment), inventory (items, stores, movements, counts), assets (register, depreciation schedules) and budgets follow the AccrualPlus spec §3.2–3.5/3.10 and AdhereHR `0010/0011/0036/0037`. Their detailed DDL is written in the Phase 2 and Phase 7 plans.

## 6. HR & payroll (ported from AdhereHR)

```mermaid
erDiagram
  SCHOOL ||--o{ DEPARTMENT : has
  STAFF ||--o{ STAFF_ATTENDANCE : clocks
  STAFF ||--o{ LEAVE_RECORD : takes
  LEAVE_RULE ||--o{ LEAVE_BALANCE : accrues
  STAFF ||--o{ PAY_COMPONENT : earns
  PAYROLL_PERIOD ||--o{ PAYROLL_RUN : runs
  PAYROLL_RUN ||--o{ PAYSLIP : produces
  STAFF ||--o{ LOAN : borrows
  STAFF ||--o{ CLAIM : submits
  STAFF ||--o{ ERRAND : runs
  STAFF ||--o{ COMPLIANCE_RECORD : holds
  STAFF ||--o{ PERFORMANCE_REVIEW : appraised
  JOB_POSTING ||--o{ APPLICATION : receives
  STAFF ||--o{ ONBOARDING_CASE : starts
  STAFF ||--o{ OFFBOARDING_CASE : exits
  STAFF {
    uuid id
    text staff_no
    text category "teaching|non_teaching"
    uuid site_id "campus"
    text shift
    text trcn_no
    date trcn_expires_on
    bool safeguarding_cleared
    bytea bank_account_enc "Restricted"
  }
  COMPLIANCE_RECORD {
    uuid staff_id
    text item "police_clearance|references|safeguarding_training|medical"
    date expires_on
    text status
  }
```

Statutory rule tables (`tax_rules`, `cra_rules`, `provident_fund_rules`, `nhf_rules`, `nhis_rules`, `overtime_rules`) are ported as **effective-dated, versioned rule data** from AdhereHR `0005_payroll`.

## 7. Care, activities, careers, comms (summary)

| Context | Core tables |
|---|---|
| `care` | `clinic_visit`, `medication_consent`, `medication_dose`, `allergy`, `immunisation`, `counselling_case` (Restricted), `counselling_note` (Restricted), `safeguarding_concern` (Restricted-DSL), `safeguarding_chronology`, `anonymous_report`, `behaviour_event`, `house_points`, `suspension_case`, `wellbeing_checkin` |
| `ops` | `maintenance_ticket`, `pm_schedule`, `utility_reading`, `facility_booking`, `transport_route`, `bus_stop`, `bus_allocation`, `bus_scan`, `dining_scan`, `diet_flag` |
| `activities` | `club`, `club_membership`, `event`, `excursion`, `consent_form`, `award`, `media_item` (consent-gated) |
| `careers` | `career_profile`, `assessment_result`, `university`, `course`, `subject_requirement`, `application_tracker`, `opportunity` (job/internship), `mentorship_link` (vetted), `donation` |
| `comms` | `announcement`, `delivery`, `thread`, `message` (logged), `pta_meeting`, `survey`, `newsletter` |
| `platform` | `plan`, `feature_flag`, `tenant_usage_daily`, `saas_invoice`, `support_ticket`, `broadcast`, `security_event`, plus aggregate views `v_tenant_kpis`, `v_platform_kpis`, `v_geo_schools` |
