# Eventora Coding Standards

These standards apply once Phase 1 implementation begins.

## Architecture

- Modular monolith. Do not introduce microservices without an explicit architecture change.
- Keep API routes, schemas, services, repositories, models, jobs, and policies separate.
- Do not place business logic in route handlers.
- All database access goes through scoped repositories or services.
- Use dependency injection for sessions, current user, tenant context, and services.

## Backend

- Typed Python, Pydantic schemas, SQLAlchemy 2.x, Alembic migrations.
- API version prefix: `/api/v1`.
- Centralized exception handling and structured JSON logging.
- Paginate large datasets.
- Use database transactions for registration, payment, import, and scan workflows.
- Use idempotency keys for checkout, webhooks, scans, and imports.
- Document APIs through OpenAPI.
- Write unit and integration tests, including tenant isolation tests.

## Frontend

- Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui.
- React Hook Form and Zod for forms.
- TanStack Query for server state.
- Zustand only where client-side state is required.
- Separate shells for platform, planner, event, staff, scanner, public microsite, and attendee portal.
- Permission-aware navigation is UI-only. Backend authorization remains mandatory.
- Every form and button must have a defined behavior.
- Implement loading, empty, error, and success states.

## Security

- Never hardcode secrets.
- Never trust frontend permissions, organization IDs, or event IDs.
- Never expose gateway secrets, database credentials, or unnecessary sensitive fields.
- Hash passwords with Argon2id.
- Store sessions in Redis and issue HttpOnly Secure cookies.
- Encrypt payment gateway credentials at rest.
- Validate uploads by type, size, and ownership.
- Keep attendee documents and biometric artifacts in private storage.

## Data

- UUID primary keys internally; human-readable codes unique per event.
- Tenant-owned rows carry `organization_id`. Event-owned rows also carry `event_id`.
- Use composite foreign keys to prevent cross-event references.
- JSONB is allowed for form answers, theme config, template layout, and provider metadata. Core entities stay relational.
- Store timestamps in UTC and render them in the event timezone.
- Soft-delete operational records where appropriate. Financial, scan, audit, and ticket-issue rows are append-only.

## Quality bar

- No mock dashboards presented as completed functionality.
- No hardcoded sample data in production workflows.
- Seed data is allowed only for development and testing.
- Incomplete work must be documented in [PROGRESS.md](PROGRESS.md).
- Do not silently change the approved architecture. Propose conflicts before changing them.
