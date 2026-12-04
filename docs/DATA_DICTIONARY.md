# Data Dictionary & Classification

Every column carries one classification. The classification drives encryption, RLS policy, logging, export and retention. In Phase 1 this becomes machine-readable (`docs/data_classification.yaml`). A migration lint fails CI if a new column has no classification.

## 1. Classification levels

| Level | Meaning | Controls |
|---|---|---|
| **P — Public** | Safe to publish (school name, logo, public calendar) | None beyond integrity |
| **I — Internal** | Normal operational data (class names, timetables, item lists) | Tenant RLS, role permission |
| **C — Confidential** | Personal data or money (names, contacts, grades, fees, payroll totals) | Tenant RLS, relationship rules, masked in logs, export requires permission + audit |
| **R — Restricted** | High-harm personal data (DOB, home address, NIN/BVN, bank account, staff medical, disciplinary) | All of C, plus field-level encryption (ADR-0019), plus every read audited |
| **RC — Restricted-Child** | Sensitive data about a minor (health, counselling, safeguarding, SEN, photos) | All of R, plus need-to-know policies (named roles only), no platform access, no AI processing without DPA + opt-in, never in shareable infographics |

## 2. Key entities

| Table.column | Class | Encrypted | Notes / retention |
|---|---|---|---|
| tenancy.tenant.name, slug | I | — | Life of contract + 6 years |
| identity.user.email, phone_e164 | C | — | Blind index for lookup |
| identity.user.password_hash | R | hashed (Argon2id) | Never exported |
| identity.mfa_device.secret | R | yes | Security table, not readable at runtime |
| school.student.first_name, last_name | C | — | Life + 6 years after leaving; transcripts kept permanently by policy |
| school.student.date_of_birth | R | yes | |
| school.student.home_address | R | yes | |
| school.student.photo_file_id | RC | object encrypted | Shown only to staff with a relationship + gate guards at pickup |
| school.student.nin | R | yes + blind index | Optional field |
| school.guardian.* contact | C | — | |
| school.guardian_link.can_pickup | C | — | Changes audited |
| academic.score.value | C | — | Permanent (results record) |
| exam.score_amendment.reason | C | — | Permanent |
| exam.report_card.file | C | object | Permanent |
| fees.fee_invoice.* | C | — | 6 years after final transaction (tax law; to be confirmed by accountant) |
| ledger.journal_* | C | — | 6+ years; never deleted |
| pay.webhook_events.body | C | — | Immutable; 6 years |
| pay.connections.signing_secret | R | yes (tenant key) | Security table |
| wallet.wallet_txn.* | C | — | 6 years |
| hr.staff.bank_account | R | yes | Masked `****1234` in UI |
| procurement.vendor.bank_account_no | R | yes | Masked; a change needs re-verification and alerts the Bursar (ADR-0021) |
| procurement.vendor.tax_id | C | — | |
| codes.code_hash (gate pass / pickup / reunification) | R | hashed | Plain code never stored; expires; single use (ADR-0023) |
| notifications.inbound_message.body | C | — | Retained with its thread; no RC in outbound bodies |
| notifications.call_log.recording | C | object encrypted | Retention per school policy (default 1 year) |
| hr.staff.bvn, nin | R | yes + blind index | |
| hr.compliance_record.document | R | object encrypted | Police clearance etc. |
| payroll.payslip.* | R | — | Access: own payslip, HR, payroll officer |
| care.clinic_visit.symptoms, treatment | RC | yes | Nurse/doctor only; parent sees summary |
| care.allergy.flag_label | C | — | e.g. "nut allergy"; visible to kitchen/house parent (need-to-know) |
| care.allergy.clinical_detail | RC | yes | Nurse only |
| care.counselling_note.body | RC | yes | Counsellor only; DSL by break-glass |
| care.safeguarding_concern.* | RC | yes | DSL + deputy DSL only; principal by break-glass |
| care.anonymous_report.body | RC | yes | Reporter identity never stored |
| care.behaviour_event.* | C | — | Retention: end of schooling + 1 year, except exclusions |
| care.wellbeing_checkin.score | RC | — | Aggregated for pastoral staff; individual only to house parent/counsellor |
| activities.media_item | RC | object | Displayed only if `consent.photo=true` |
| careers.mentorship_link.* | C | — | Mentor must be safeguarding-vetted |
| comms.message.body | C | — | Retained for safeguarding review: 2 years |
| audit.events.* | C | — | Immutable; 7 years |
| analytics.* | C (aggregated) | — | Rebuilt; no RC columns copied |
| platform.v_* | I | — | Aggregates only, counts < 5 suppressed |

## 3. Rules that follow from classification

1. **Logs:** C/R/RC values never appear in logs; IDs are logged, and user IDs are hashed. A structlog processor drops known field names.
2. **Exports:** any export containing C+ data requires the `*.export` permission, is watermarked with the user and time, and is audited. RC exports require a second approver.
3. **AI:** RC data is never sent to an external model. C data only with tenant opt-in, a DPA, and identifiers stripped.
4. **Infographic packs:** only aggregated metrics, with no RC and no individual student names unless the pack is for that student's own guardian.
5. **Platform plane:** sees I-level metadata and aggregate counts only.
6. **Test data:** seed and fixtures are synthetic (Faker with a Nigerian locale). Production data is never copied to dev.
