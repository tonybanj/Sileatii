# Data Protection Impact Assessment (draft)

Framework: **Nigeria Data Protection Act 2023 (NDPA)** and NDPC guidance; GDPR principles for international schools. **This draft must be reviewed by a qualified data protection professional (a licensed DPCO) before launch.** Statements about legal requirements here are working assumptions to be confirmed.

## 1. Roles
| Party | Role |
|---|---|
| School (tenant) | **Data controller** for student, guardian, staff and alumni data |
| 247mobileNG | **Data processor** for tenants; **controller** for its own SaaS customer/billing data and platform telemetry |
| Sub-processors | Hosting (AWS), email (SES), SMS/WhatsApp providers, payment gateways, error tracking. Listed in a public sub-processor register, with tenant notice before changes |

A Data Processing Agreement (DPA) template is signed at tenant onboarding.

## 2. Processing activities
| Activity | Data subjects | Data | Lawful basis (assumed) | Necessity |
|---|---|---|---|---|
| Admissions & SIS | Students, guardians | Identity, contact, DOB, prior school | Contract with guardian; legitimate interest | Core |
| Attendance, boarding, gate | Students, staff, visitors | Presence, times, photos for pickup | Legal duty of care; legitimate interest | Core (safety) |
| Exams & results | Students | Scores, comments | Contract | Core |
| Fees & wallet | Guardians, students | Invoices, payments, wallet spend | Contract; legal (tax records) | Core |
| Health & sick bay | Students, staff | Health data (sensitive) | **Explicit consent** + vital interests in emergencies | Necessary for care |
| Counselling & safeguarding | Students | Highly sensitive | Legal duty / vital interests; consent where appropriate | Necessary; strictest controls |
| HR & payroll | Staff, applicants | Identity, bank, tax, pension, vetting | Contract; legal obligation | Core |
| Careers & alumni | Students, alumni, employers | Profiles, applications | Consent | Optional |
| Photos & media | Students | Images | **Consent** (per purpose) | Optional |
| AI features | Students, staff | Derived scores | Legitimate interest + opt-in; human decision | Optional, off by default |
| Platform analytics | Tenants (aggregate) | Usage counts | Legitimate interest | Aggregated, no individuals |

## 3. Risks and mitigations
| Risk | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|
| Cross-tenant breach | Low | Severe | RLS + signed context + leakage suite (THREAT_MODEL §2) | Low |
| Unauthorised staff access to child health/safeguarding | Medium | Severe | RC classification, named-role policies, BG with alerts, access reviews | Low |
| Child located by restricted party | Low | Severe | Restricted guardian flag; registrar-controlled links | Low |
| Payment data compromise | Low | High | No card data stored (gateway tokens); webhook signing | Low |
| Over-retention | Medium | Medium | Retention schedules per class (DATA_DICTIONARY); automated purge jobs with legal hold | Low |
| Profiling harms (AI at-risk flags) | Medium | Medium | Explainable factors, human review, opt-in, no automated decisions | Low |
| Transfer outside Nigeria (hosting region) | Depends on ADR-0018 | Medium | Assess adequacy/safeguards; consider af-south-1 or in-country on-prem; document transfer basis | To decide |
| Breach notification failure | Low | High | Incident runbook with NDPC notification timeline (confirm current requirement, commonly cited as 72 hours), tenant notification by processor | Low |

## 4. Data subject rights
Self-service export of a guardian's own and their children's data (Phase 6), correction requests routed to the registrar/HR, deletion subject to legal retention, and objection to optional processing (media, AI, careers). Requests are tracked with deadlines in the platform's DSR register.

## 5. Children-specific design principles
1. Default privacy: student profiles are never public; alumni opt in once adult.
2. Minimisation: kitchen sees "nut allergy", not a diagnosis; gate sees a photo, not a medical record.
3. No profiling for marketing; no advertising.
4. Age-appropriate notices in the student portal.
5. Consent captured from guardians and refreshed annually for media and trips.

## 6. Sign-off
| Role | Name | Date | Decision |
|---|---|---|---|
| Product owner | | | |
| DPO / DPCO reviewer | | | |
| Security lead | | | |
