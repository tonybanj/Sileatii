# School ERP (working name)

A multi-tenant SaaS School Management & Intelligence Platform for **day, boarding and mixed schools**, Nigeria-first. A 247mobileNG product.

It is built on Django 5.2 LTS, Django REST Framework and PostgreSQL 16 (with row-level security), with Celery and Redis for background work. Production runs on Red Hat Enterprise Linux 9 in rootless Podman containers with SELinux enforcing. It is being built in a cloud development workspace now and will move to AWS later.

## Status

| Phase | State |
|---|---|
| 0 — Architecture | Approved 2026-12-04 |
| **1 — Platform foundations** | Step 1 (secure core) done. Steps 2–5 (login/MFA, roles, Super Admin, ops) to follow |
| **2 — Ledger & money** | **Step 1 (ledger engine) done: ported from AccrualPlus, 347 tests green.** Next: fees and invoicing |
| 3–9 | Not started |

## Run it

Needs PostgreSQL 16 and Python 3.12+ (or use `docker compose up` / `podman compose up`).

```bash
pip install -r requirements/dev.txt
cp .env.example .env            # dev values only
python scripts/bootstrap_db.py  # roles, database, extensions, migrations
python -m pytest -q             # rebuilds a separate test database each run
```

What's built so far:
- **Database:** roles, a signed tenant context, row-level security forced on every table, and a hash-chained audit log (`db/sql/`).
- **Django:** tenant routing by subdomain and an ORM that fails closed with no tenant.
- **Kernel:** outbox and document numbering.
- **Containers:** a Red Hat UBI 9 image, plus a compose file that works with Docker or Podman.
- **CI:** tests, lint, Django's deploy checklist, Bandit, pip-audit, gitleaks and Trivy.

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
| [docs/prompts/PARENT_PORTAL_PROMPT.md](docs/prompts/PARENT_PORTAL_PROMPT.md) | Parent Portal & four-way messaging build prompt |
| [docs/integrations/ADHEREHR_INTEGRATION.md](docs/integrations/ADHEREHR_INTEGRATION.md) | How AdhereHR provides HR, payroll, procurement and inventory |
| [docs/phases/phase-1-plan.md](docs/phases/phase-1-plan.md) | Phase 1 plan and progress |
| [docs/phases/phase-2-plan.md](docs/phases/phase-2-plan.md) | Phase 2 (ledger & money) plan and progress |

## Reference implementations
- `tonybanj/AccrualPlus`: ledger, tenancy, audit and Nigerian payments designs (parked, Phase 0 + 1 tested).
- `tonybanj/adherehr-cloud`: HR, payroll, attendance, procurement, hiring and billing data model.
