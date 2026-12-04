# Architecture

Working name: **School ERP** (replace with the product name when chosen). Owner: 247mobileNG.
Read with: `DECISIONS.md` (the why), `ERD.md` (the data), `PERMISSIONS.md` (who), `THREAT_MODEL.md` (what can go wrong).

## 1. System context (C4 level 1)

```mermaid
flowchart LR
  subgraph People
    SA[Super Admin / Platform Ops<br/>247mobileNG]
    SCH[School leadership<br/>Proprietor, Principal, Bursar, HR]
    STF[Staff<br/>Teachers, House parents, Nurse, Security, Maintenance]
    PAR[Parents & Guardians]
    STU[Students]
    ALU[Alumni & Employers]
  end

  SYS[(School ERP Platform)]

  SA -->|runs the SaaS| SYS
  SCH -->|configures & oversees| SYS
  STF -->|daily operations| SYS
  PAR -->|fees, results, exeat, messages| SYS
  STU -->|timetable, CBT, results, careers| SYS
  ALU -->|jobs, mentoring, donations| SYS

  SYS -->|payments & webhooks| PAY[Paystack · Monnify/Moniepoint · Flutterwave · OPay]
  SYS -->|statements| BANK[Bank feeds / statement files]
  SYS -->|email| SES[Amazon SES]
  SYS -->|SMS / WhatsApp| MSG[Termii · Twilio · WhatsApp Business]
  SYS -->|SSO| IDP[Google Workspace · Microsoft Entra]
  SYS -->|clock-in devices| BIO[Biometric terminals]
  SYS <-->|SSO, events, journals| AHR[AdhereHR<br/>HR, payroll, procurement, inventory]
  SYS -->|backups & anchors| WORM[(Off-site WORM storage)]
```

## 2. Containers (C4 level 2)

```mermaid
flowchart TB
  subgraph Edge
    NGX[Nginx<br/>TLS, HSTS, rate limits, WAF rules]
  end

  subgraph TenantPlane[Tenant plane - *.domain]
    WEB[Django web<br/>HTMX consoles: School Admin, Staff, Parent, Student, Alumni]
    API[Django REST API /api/v1<br/>mobile apps, kiosks, integrations]
    HOOK[Webhook receiver<br/>signature check, store raw, 200 fast]
  end

  subgraph PlatformPlane[Platform plane - admin.domain, VPN + passkeys]
    PADM[Super Admin console<br/>tenants, plans, billing, health, security center]
  end

  subgraph Workers
    CEL[Celery workers<br/>outbox relay, posting jobs, notifications,<br/>report cards, analytics refresh, reconciliation]
    BEAT[Celery beat<br/>schedules]
  end

  subgraph Data
    PG[(PostgreSQL 16<br/>RLS, signed context,<br/>ledger + audit definer functions)]
    RO[(Read replica / analytics schema)]
    RED[(Redis<br/>broker, cache, rate limits)]
    OBJ[(Object storage<br/>S3 / MinIO, private, AV-scanned)]
    VAULT[(Secrets & KMS)]
  end

  subgraph Clients
    AND[Android app]
    IOS[iOS app]
    WIN[Windows MSIX]
    KIO[Kiosk tablets<br/>gate, dining, hostel]
  end

  NGX --> WEB & API & HOOK
  NGX --> PADM
  AND & IOS & WIN & KIO --> NGX
  WEB & API & HOOK --> PG
  WEB & API --> RED
  WEB & API --> OBJ
  PADM --> PG
  CEL --> PG & RED & OBJ
  CEL --> RO
  WEB --> RO
  PADM --> RO
  WEB & API & CEL & PADM --> VAULT
```

**Key rules**
- Tenant-plane processes connect as `edu_app` / `edu_worker`, so every query is under RLS.
- The platform plane connects as `edu_platform` and sees aggregate views only.
- Webhooks are stored raw first and processed by triggers and workers afterwards (AccrualPlus payments spec).
- Workers are the only path to external side effects, via the outbox.

## 3. Bounded contexts (Django apps)

| Layer | Apps |
|---|---|
| **Kernel** | `core` (ids, money, numbering, outbox), `tenancy`, `identity`, `access`, `audit`, `files`, `notifications`, `crypto` |
| **Platform** | `platform_admin`, `billing_saas`, `support`, `security_center` |
| **School core** | `school_setup`, `calendar`, `admissions`, `students` (SIS), `guardians`, `idcards` |
| **Academics** | `academics` (scheme of work, lesson notes, assignments), `timetable`, `exams` (assessments, CBT, results, report cards, transcripts), `library` |
| **Daily ops** | `attendance`, `boarding` (hostels, roll call, exeat, visitors), `transport`, `security_ops` (gate, incidents, emergency), `dining` |
| **Finance** | `finance_ledger`, `finance_fees` (AR), `payments_ng`, `banking`, `procurement` (AP), `inventory`, `assets`, `wallet`, `budgets`, `tax` |
| **People** | `hr_core`, `staff_attendance`, `leave`, `payroll`, `loans_claims`, `hiring`, `onboarding`, `offboarding`, `performance`, `errands`, `tasks_meetings` |
| **Care & future** | `health` (sick bay), `counselling`, `safeguarding`, `behaviour`, `activities`, `careers`, `alumni` |
| **Insight** | `metrics` (governed catalogue), `analytics` (star schema), `charts`, `reports` (builder), `ai_assist` |
| **Comms** | `comms` (announcements, messaging, PTA, surveys, newsletters) |

Dependencies point **down** only. Kernel depends on nothing, finance depends on kernel, and fees depends on ledger and payments. `import-linter` enforces this.

```mermaid
flowchart TB
  Insight --> Finance & People & Ops & Academics & Care
  Platform --> Kernel
  Care --> SchoolCore
  Ops --> SchoolCore
  Academics --> SchoolCore
  People --> Finance
  Finance --> Kernel
  SchoolCore --> Kernel
  Comms --> Kernel
  Insight[Insight]
  Platform[Platform]
  Care[Care & future]
  Ops[Daily ops]
  Academics[Academics]
  People[People]
  Finance[Finance]
  SchoolCore[School core]
  Comms[Comms]
  Kernel[Kernel]
```

## 4. Request lifecycle (tenant plane)

```mermaid
sequenceDiagram
  participant C as Client
  participant N as Nginx
  participant D as Django middleware
  participant P as PostgreSQL
  C->>N: HTTPS greenfield.domain/fees/
  N->>D: forward (rate limit, headers)
  D->>D: resolve tenant from host, load session, check MFA freshness
  D->>P: BEGIN, SELECT ctx.enter_tenant(session_token, tenant_id)
  P-->>D: signed context set (SET LOCAL + HMAC)
  D->>D: view then rules check then selector (scoped queryset)
  D->>P: queries (RLS filters by ctx.require_tenant_id())
  D->>P: services write then audit.append() then outbox insert
  D->>P: COMMIT
  D-->>C: HTML fragment / JSON
```

## 5. Money flow: a parent pays school fees

```mermaid
sequenceDiagram
  participant PA as Parent
  participant GW as Monnify / Paystack
  participant H as Webhook receiver
  participant DB as PostgreSQL (pay.* triggers)
  participant W as Worker
  participant L as ledger.post_entry
  PA->>GW: transfer to student's dedicated virtual account
  GW->>H: webhook (signed)
  H->>H: verify signature, reject if invalid
  H->>DB: INSERT pay.webhook_events (raw, immutable)
  DB->>DB: t2 normalise then provider_transactions
  DB->>DB: t5 automatch (reference or unique exact amount) else exception
  DB->>DB: t4 apply match then invoice settled, outbox: post receipt
  W->>L: build draft (Dr provider clearing, Cr fees receivable) and post
  L-->>W: journal number (gap-free)
  W->>PA: receipt (email/SMS/WhatsApp) via outbox
  Note over DB,W: Later: settlement batch balances, bank line matches settlement (t7, t8)
```

## 6. Deployment views

### 6.1 Now: cloud dev workspace + GitHub + CI (ADR-0016)
```mermaid
flowchart LR
  DEV[Cloud dev workspace<br/>Docker Compose: web, worker, beat, postgres, redis, minio, mailpit] -->|git push| GH[(Private GitHub repo)]
  GH --> CI[GitHub Actions<br/>tests, leakage, matrix, Bandit, Semgrep,<br/>pip-audit, Trivy, gitleaks, OpenSCAP on RHEL VM]
```

### 6.2 Later: AWS (ADR-0018 decides the exact services)
```mermaid
flowchart TB
  U[Users] --> R53[Route 53] --> ALB[Load balancer + AWS WAF]
  ALB --> A1[RHEL 9 app host A<br/>Podman Quadlets: nginx, web, api]
  ALB --> A2[RHEL 9 app host B]
  A1 & A2 --> RDS[(PostgreSQL 16, Multi-AZ)]
  W1[RHEL 9 worker host<br/>celery, beat] --> RDS
  A1 & A2 & W1 --> EC[(Redis)]
  A1 & A2 & W1 --> S3[(S3 private buckets)]
  RDS -->|encrypted snapshots + PITR| BK[(Backup account, Object Lock)]
  ADM[admin.domain via VPN] --> A1
```

### 6.3 On-prem (dedicated school)
A single RHEL 9 server (or two for HA) runs the same Quadlets plus local PostgreSQL, Redis and MinIO. It ships encrypted backups off-site to the school's chosen bucket and stays offline-tolerant for gate/attendance. Licence and updates are pulled from the platform; there is no inbound access by 247mobileNG unless a support grant is active.

## 7. Cross-cutting

| Concern | Approach |
|---|---|
| Config | django-environ; `config/settings/{base,dev,test,prod,platform}.py` |
| Logging | structlog JSON with `tenant_id`, `request_id`, `user_id` (hashed); no PII in logs |
| Tracing/metrics | OpenTelemetry → collector → Grafana/Prometheus; Sentry with PII scrubbing |
| i18n | Django i18n, English first; `yo`, `ha`, `ig`, `fr` catalogues ready |
| Accessibility | WCAG 2.1 AA; axe checks in Playwright E2E |
| Time | `Africa/Lagos` default per tenant; dates vs timestamps per ADR-0005 |
| Files | uploads → quarantine bucket → ClamAV → clean bucket; signed URLs ≤ 5 min |
| Rate limits | Nginx + django-ratelimit (per IP, per user, per tenant) |
