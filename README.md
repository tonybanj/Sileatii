# School ERP (working name)

A multi-tenant SaaS School Management & Intelligence Platform for **day, boarding and mixed schools**, Nigeria-first. A 247mobileNG product.

It is built on Django 5.2 LTS, Django REST Framework and PostgreSQL 16 (with row-level security), with Celery and Redis for background work. Production runs on Red Hat Enterprise Linux 9 in rootless Podman containers with SELinux enforcing. It is being built in a cloud development workspace now and will move to AWS later.

## Status

| Phase | State |
|---|---|
| **0 — Architecture** | **Documents written, awaiting owner approval** |
| 1 — Platform foundations (tenancy, identity, audit, Super Admin v1) | Not started |
| 2 — Ledger & money (ported from AccrualPlus) | Not started |
| 3–9 | Not started |

## Documents

| File | What it is |
|---|---|
| [docs/MASTER_PROMPT.md](docs/MASTER_PROMPT.md) | The full product and build specification (v2.0) |
| [CLAUDE.md](CLAUDE.md) | Working rules for Claude Code in this repo |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 20 architecture decision records |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Context, containers, bounded contexts, flows, deployment (Mermaid) |
| [docs/ERD.md](docs/ERD.md) | Core entities and relationships |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Data classification and handling rules |
| [docs/PERMISSIONS.md](docs/PERMISSIONS.md) | Platform and school role × resource × action matrix, segregation of duties |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | STRIDE threat model, with a test for each control |
| [docs/DPIA.md](docs/DPIA.md) | Data protection impact assessment (NDPA 2023), draft for DPCO review |
| [docs/RHEL_HARDENING.md](docs/RHEL_HARDENING.md) | RHEL 9 / SELinux / Podman / PostgreSQL hardening and OpenSCAP verification |
| [docs/PORTING_LOG.md](docs/PORTING_LOG.md) | What is reused from AccrualPlus and AdhereHR, and where it lands |
| [docs/METRICS_CATALOGUE.md](docs/METRICS_CATALOGUE.md) | Every dashboard metric and infographic, with definitions and permissions |
| [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | Decisions needed from the product owner |

## Reference implementations
- `tonybanj/AccrualPlus`: ledger, tenancy, audit and Nigerian payments designs (parked, Phase 0 + 1 tested).
- `tonybanj/adherehr-cloud`: HR, payroll, attendance, procurement, hiring and billing data model.
