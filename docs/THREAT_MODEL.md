# Threat Model (STRIDE)

Scope: tenant plane, platform plane, workers, database, payment webhooks, mobile/kiosk clients, RHEL hosts.
Method: STRIDE per element and per high-value flow. Each threat has a control and **a test or check that proves the control**. Untested controls count as absent.

Assets, in order of harm: (1) children's safety and RC data, (2) money (fees, wallets, payroll, vendor payments), (3) integrity of grades/results, (4) staff personal and bank data, (5) availability at peak (result release, resumption), (6) platform reputation.

## 1. Adversaries
| Actor | Motive | Capability |
|---|---|---|
| Outside attacker | Ransom, data theft, fraud | Phishing, credential stuffing, web exploits, webhook forgery |
| Student | Change grades, skip class, bypass exeat, cheat CBT | Authenticated low-privilege, shared devices, social engineering of staff |
| Parent (malicious or estranged) | Access a child they're not allowed to, locate a child | Authenticated parent, social engineering of the registrar |
| Insider: staff | Fee/payroll fraud, grade-for-pay, abuse | Legitimate role access |
| Insider: platform staff | Snooping, data sale | Super Admin console |
| Predatory adult | Contact children | Alumni/mentor accounts, fake guardian, messaging |
| Rival school / tenant | Data theft from another tenant | Valid tenant account on the same platform |

## 2. Cross-tenant isolation
Port of the AccrualPlus 25-vector tenancy threat model (`AccrualPlus/docs/architecture/01-tenancy.md` §7). Highest-risk vectors and their controls:

| # | Vector | Control | Proof |
|---|---|---|---|
| T1 | Query without tenant filter (ORM bug) | RLS FORCE on every table; tenant-scoped managers | Leakage suite: for every tenant table, tenant B reads/updates/deletes tenant A rows → 0 rows |
| T2 | SQL injection sets tenant context | Signed context (ADR-0003); raw `set_config` refused | Test: forged GUC → error LT001/LT002 |
| T3 | FK pointing to another tenant's row | Composite `(tenant_id, id)` FKs | Migration lint + DDL tests |
| T4 | Background job runs with wrong tenant | Celery base task requires `tenant_id`, calls `ctx.enter_system`; no "all tenants" default | Test: job without tenant fails |
| T5 | Cache key collision | Cache keys prefixed with tenant + user; no shared HTML fragments | Unit test on key builder |
| T6 | File URL guessing | Private buckets, signed URLs ≤ 5 min, object key includes tenant | Test: other tenant's signed URL refused |
| T7 | Search/analytics leak | Analytics schema has the same RLS; platform views aggregate with k ≥ 5 | Leakage suite covers `analytics.*` |
| T8 | Webhook delivers tenant B's reference to tenant A | Triggers run under RLS; no match → exception | AccrualPlus payments scenario 5 ported |
| T9 | Support/platform staff browse tenant data | Separate plane + `edu_platform` role sees aggregates only; support grant required | Test: platform role SELECT on tenant table → denied |
| T10 | Subdomain/host header spoofing | Allowed hosts list; tenant resolved from verified host + session membership | Test: session from tenant A on host B → 403 |

## 3. STRIDE by component

### 3.1 Identity & sessions
| STRIDE | Threat | Control | Proof |
|---|---|---|---|
| S | Credential stuffing | Argon2id, breached-password check, django-axes lockout, rate limits, MFA for staff | Tests + load test of lockout |
| S | SIM-swap OTP takeover (common in NG) | Passkeys/TOTP preferred over SMS for staff; SMS OTP only for parents' low-risk actions; step-up for payments and bank changes | Policy test per action |
| S | Session hijack | Secure, HttpOnly, SameSite cookies; rotation on login and privilege change; device binding for staff app | Tests |
| E | Parent self-links to a child | Links only created by the registrar after verification; parent can only *request* | Permission test |
| R | User denies action | Hash-chained audit with actor from signed context | Chain verifier test |

### 3.2 Finance
| STRIDE | Threat | Control | Proof |
|---|---|---|---|
| T | Edit a posted journal / receipt | Writer role + immutability guard (LG002) | Ported AccrualPlus mutation tests |
| T | Forge webhook "payment received" | Provider signature verification (HMAC/IP rules per provider); raw body stored; amount re-verified by API call where the provider supports it | Test with bad signature → 401, nothing stored as processed |
| T | Replay a webhook | Unique (connection, event key) | Test |
| E | Cashier voids receipts and pockets cash | Void after cash-up needs Bursar; daily cash-up variance alerts; anomaly detection on voids | Test + anomaly rule test |
| E | Payroll: change bank account to attacker's | Re-verification + HR approval + Bursar alert + 24h cooling-off before next run | Test |
| E | Ghost staff on payroll | Payroll only for staff with active contract + attendance in period; new staff in run flagged | Rule test |
| I | Fee balances visible to other parents | Relationship rules + RLS | Permission suite |
| D | Wallet double-spend offline | Offline spend limit per day; server reconciliation → exception if negative | Offline sync test |

### 3.3 Exams & results
| STRIDE | Threat | Control | Proof |
|---|---|---|---|
| T | Teacher changes score after publication | Immutability; amendment workflow (HOD + Principal) | Test |
| T | Student edits score via IDOR | Selector scoping + object rules | Permission suite |
| T | Forged report card / transcript | Verification QR → signed token → public verify page showing hash match | Test |
| I | CBT question leak | Question bank encrypted at rest, papers assembled per candidate at start, lockdown mode, randomisation | Test |
| R | "I didn't enter that score" | Audit with device + IP | Chain test |

### 3.4 Child safety
| STRIDE | Threat | Control | Proof |
|---|---|---|---|
| S | Stranger collects child | Pickup only by authorised guardian (photo shown on guard device) or one-time code issued by parent; exeat QR bound to pickup person | E2E test |
| I | Estranged parent locates child (court order) | `guardian_link.restricted` flag hides location/contact/timetable; registrar-only change with document | Test |
| I | Counselling/safeguarding notes exposed | RC encryption + named-role policies + involved-party exclusion + BG | Permission suite |
| E | Predatory adult messages a child | No private adult–child channels; all messaging logged and moderated; mentors vetted; keyword alerts to DSL | Test: DM endpoint absent for adult→student |
| I | Photos of children published without consent | Consent check at render; media without consent never served | Test |
| D | Missing student not noticed | Roll-call exceptions escalate within minutes; emergency headcount | E2E test |

### 3.5 Platform plane
| STRIDE | Threat | Control | Proof |
|---|---|---|---|
| S | Super Admin account phished | Passkeys only, VPN/IP allowlist, short sessions, separate domain/cookie | Config test |
| E | Support agent reads child data | Support grant (school-issued, time-boxed), dual-chain audit, banner in school UI | Test |
| T | Rogue admin deletes tenant | Two-person rule for destructive ops; soft-suspend first; backups in separate account with Object Lock | Test + restore drill |

### 3.6 Hosts & supply chain (RHEL)
| Threat | Control | Proof |
|---|---|---|
| Container escape | Rootless Podman, SELinux enforcing (container_t), dropped caps, read-only rootfs, seccomp | OpenSCAP + `podman inspect` checks in CI |
| Vulnerable dependency | pip-audit, Trivy, Dependabot, pinned hashes (`pip-compile --generate-hashes`) | CI gate |
| Leaked secret | gitleaks in CI and pre-commit; vault-injected secrets; rotation runbook | CI gate |
| Unpatched OS | dnf-automatic security updates, Insights/OpenSCAP drift reports | Nightly report |
| Ransomware on DB | Encrypted backups to a separate account with Object Lock; quarterly restore test | Drill record |

## 4. Residual risks (accepted until stated phase)
- Per-tenant audit chain serialises writes (AccrualPlus known ceiling); acceptable until the load test in Phase 9.
- SMS OTP remains for parents in low-risk flows because of smartphone and data constraints; mitigated by step-up rules.
- Biometric device SDKs are third-party binaries; they're isolated on the kiosk network segment.
- No external penetration test until Phase 9.
