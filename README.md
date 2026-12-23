# What persists

Postgres is Compose service eventora-postgres-1 on port 5432, with data in the named volume postgres_data. Stopping containers, restarting the machine, or shutting down Docker keeps that data as long as the volume is not deleted.

That volume currently holds:

Schema through Phase 7 (23fae9be295c)
Super Admin admin@eventora.com
Planner asha@northstar.example.com
Harbor Leadership Forum and the registrations/attendees from verification
Migration vs seed

alembic upgrade head only applies schema changes. It does not create users.

Users and demo data are not recreated by migration. The API seed on startup only ensures permissions, roles, microsite themes, and the Super Admin if missing. Planner accounts, events, and attendees stay in Postgres.

Tomorrow

Start the stack, then the API and frontend:

docker compose up postgres redis -d
cd backend && uv run uvicorn app.main:app --reload
cd frontend && npm run dev
Run uv run alembic upgrade head only if a new migration was added. If the DB is already at head, Alembic does nothing.

Log in again. Redis has no persistent volume in Compose, so old sessions may be gone after Redis restarts. Accounts remain.

Do not

Run docker compose down -v — that deletes postgres_data
Re-run tests against port 5432 — tests use 5433 and wipe that test database
If Postgres is stopped tomorrow, start it; do not recreate the database unless you want a blank slate.

# Eventora

Multi-tenant SaaS event management and operations platform.

Eventora lets a central company manage multiple event planning organizations. Each planner can create and operate multiple events covering registration, attendees, payments, tickets, access control, and post-event reporting.

Phase 1 is implemented: authentication, organizations, RBAC, workspaces, Super Admin planner management, and planner dashboards.

Phase 2 is implemented: event creation wizard, settings, branding, microsite themes and builder, public event websites, and SEO metadata.

Phase 4 is implemented: payments, refunds, QR tickets, ticket and confirmation designers, and email confirmation.

Phase 5 is implemented: on-site registration and payment, QR check-in, badge printing, and a live check-in dashboard.

Phase 6 is implemented: access points and meals with shared entitlements, scanner devices, RFID cards, and live counts.

Phase 7 is implemented: program, partners, photo gallery with opt-in face matching, certificates, and feedback.

## Status

- Architecture: approved
- Current phase: Phase 7 advanced event features implemented
- Next: Phase 8 enterprise features, after Phase 7 review

## Local development

Requirements: Docker, Node.js 20.9+, Python 3.12, and `uv`.

```bash
cp .env.example .env
docker compose up postgres redis -d
cd backend && uv sync --group dev && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

The development Super Admin is `admin@eventora.com` / `ChangeMeNow!23`, taken from `SEED_SUPERADMIN_EMAIL` and `SEED_SUPERADMIN_PASSWORD`.

- Frontend: http://localhost:3000
- API: http://localhost:8000
- OpenAPI: http://localhost:8000/docs

Face matching needs two model files, downloaded once:

```bash
cd backend && uv run python -m app.modules.program.fetch_models
```

Run backend tests:

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://eventora:eventora@localhost:5433/eventora_test uv run pytest
```

The test database must exist. `docker-compose.yml` starts the application stack. Object storage is deferred until a reachable MinIO image is available; branding currently stores logo and banner URLs.

## Documentation

| Document                                                                     | Purpose                                          |
| ---------------------------------------------------------------------------- | ------------------------------------------------ |
| [documentation/FRD.md](documentation/FRD.md)                                 | Functional requirements snapshot                 |
| [documentation/ARCHITECTURE.md](documentation/ARCHITECTURE.md)               | Technical architecture, tenancy, auth, workflows |
| [documentation/DATABASE.md](documentation/DATABASE.md)                       | ER model, tables, constraints, tenant boundaries |
| [documentation/API_DOCUMENTATION.md](documentation/API_DOCUMENTATION.md)     | API module breakdown and conventions             |
| [documentation/DEVELOPMENT_ROADMAP.md](documentation/DEVELOPMENT_ROADMAP.md) | Phased delivery plan                             |
| [documentation/PHASE_1.md](documentation/PHASE_1.md)                         | Phase 1 task breakdown                           |
| [documentation/PHASE_2.md](documentation/PHASE_2.md)                         | Phase 2 implementation notes                     |
| [documentation/PHASE_3.md](documentation/PHASE_3.md)                         | Phase 3 implementation notes                     |
| [documentation/PHASE_4.md](documentation/PHASE_4.md)                         | Phase 4 implementation notes                     |
| [documentation/PHASE_5.md](documentation/PHASE_5.md)                         | Phase 5 implementation notes                     |
| [documentation/PHASE_6.md](documentation/PHASE_6.md)                         | Phase 6 implementation notes                     |
| [documentation/PHASE_7.md](documentation/PHASE_7.md)                         | Phase 7 implementation notes                     |
| [documentation/CODING_STANDARDS.md](documentation/CODING_STANDARDS.md)       | Engineering standards                            |
| [documentation/PROGRESS.md](documentation/PROGRESS.md)                       | Development progress checklist                   |
| [CHANGELOG.md](CHANGELOG.md)                                                 | Change history                                   |

## Approved architecture decisions

- Modular monolith: Next.js frontend, FastAPI backend, PostgreSQL, Redis, Celery, S3-compatible storage
- HttpOnly cookie sessions backed by Redis
- Event-scoped universal attendee identity
- Razorpay as the first live payment gateway
- V1 production slice: Phases 1–5
- Online validation required for single-use scans until Phase 8 offline support

## Planned monorepo layout

```text
eventora/
  frontend/           Next.js App Router
  backend/            FastAPI modular monolith
  infrastructure/     Docker and Nginx
  documentation/      Product and engineering docs
  docker-compose.yml
  README.md
```

## Working agreement

1. Implement one module at a time.
2. Enforce tenant isolation and backend authorization on every request.
3. Keep attendee identity separate from registration records.
4. Update architecture, database, API, and progress docs with each module.
5. Do not treat mock dashboards as completed functionality.
