# Eventora Phase 1 Task Breakdown

Status: Ready for acceptance  
Version: 1.0  
Date: 2026-12-20

Phase 1 implements the platform foundation: project setup, authentication, users, organizations, tenants, RBAC, planner membership, event membership, Super Admin planner management, and planner dashboard data.

Do not start Phase 1 application code until this breakdown is accepted. Do not start Phase 2 until Phase 1 exit criteria pass.

## Goal

A user can belong to multiple organizations and events, sign in securely, and access only authorized workspaces.

## Out of scope

- Event creation wizard and microsites
- Attendees, registrations, forms, packages, import
- Payments, tickets, scanning
- Subscription billing enforcement beyond schema placeholders if needed for later
- MFA enforcement policy beyond enrollment foundation
- Social login
- Production deployment hardening beyond local Docker Compose

## Implementation order

Work in this sequence. Each step includes migrations or code, tests, and documentation updates.

### 1. Monorepo and local infrastructure

- Create `frontend/`, `backend/`, `infrastructure/docker/`, `infrastructure/nginx/`
- Add root `docker-compose.yml` for PostgreSQL, Redis, MinIO, backend, worker, frontend, Nginx
- Add `.env.example` files with no secrets
- Add `.gitignore`
- Backend: FastAPI app, settings, structured logging, health endpoint, centralized errors
- Frontend: Next.js App Router, TypeScript, Tailwind, shadcn/ui baseline
- SQLAlchemy 2.x engine and session dependency
- Alembic initialized
- Redis client and Celery app skeleton
- OpenAPI available at backend docs URL

Exit: `docker compose up` starts API, web, Postgres, and Redis. Health checks pass.

### 2. Database foundation

Create Phase 1 migrations for:

- `users`, `user_sessions`, `login_history`, `mfa_factors`, `email_tokens`, `invitations`
- `organizations`, `organization_members`
- `events`, `event_members`
- `roles`, `permissions`, `role_permissions`, `user_role_assignments`
- `audit_logs`

Seed:

- Permission catalog for Phase 1 modules
- System roles for platform, planner, and event scopes
- One development Super Admin from environment variables, not hardcoded production credentials

Exit: migrations apply cleanly on an empty database and roll forward from zero.

### 3. Authentication and sessions

Backend:

- Argon2id password hashing
- Login, logout, current user
- Redis session store
- HttpOnly Secure SameSite cookies
- CSRF protection for cookie-authenticated browser calls
- Email verification tokens
- Forgot and reset password
- Session list and revocation
- Login history
- Rate limit and lockout on login
- MFA TOTP enrollment and challenge endpoints, optional until policy enforcement

Frontend:

- Login, forgot password, reset password, verify email
- Session-aware app shell
- Logout

Rules:

- Never store tokens in localStorage
- Never return password hashes or session secrets

Exit: a verified user can log in, see the current session, revoke sessions, and reset a password.

### 4. Users and invitations

- User profile read and update for the signed-in user
- Invitation create, resend, accept
- Account activation through invitation
- Deactivate and reactivate users where authorized
- Invitation emails through the notification adapter; local development may log the message

Exit: a planner owner can invite a user, and the invitee can activate an account without receiving a plaintext password.

### 5. Organizations and tenant context

- Create, read, update organizations
- Organization status: active, inactive, suspended, archived
- Organization membership
- Tenant context dependency resolved from the server-side session workspace
- Reject requests whose path organization ID is not in the caller's memberships
- Suspended organizations cannot be used as an active workspace except by authorized platform roles

Exit: Planner A cannot read Planner B organization data by changing the URL or payload.

### 6. RBAC

- Permission checks loaded from the database
- `require_permission()` dependency on every management endpoint
- Role assignment at platform, organization, and event scope
- Custom organization roles
- Temporary assignments with start and end timestamps
- Effective permissions endpoint for UI visibility
- Frontend navigation hides unauthorized items

Exit: the same user can be a planner admin in Org A and have no access to Org B. Backend denies unauthorized actions even if the UI is forced.

### 7. Event membership foundation

Phase 1 does not build the event wizard. It does create the membership boundary needed by later phases.

- Minimal event record sufficient for membership: organization, title, slug, status, timezone
- Super Admin or planner admin can create a stub event for membership testing
- Explicit event member assignment
- Event admin of Event A cannot access Event B without assignment
- Planner manager sees only assigned events

Exit: TC-002 and TC-003 pass against real APIs.

### 8. Workspaces and post-login routing

- List workspaces: platform, organizations, events, later scanner assignments
- Select active workspace stored in the session
- One workspace redirects automatically
- Multiple workspaces show the selector
- Suspended or unauthorized workspaces are omitted

Frontend routes:

- `/login`
- `/workspaces`
- `/platform`
- `/planner/[orgId]`
- `/events/[eventId]` foundation shell only

Exit: login lands on the correct workspace or the selector.

### 9. Audit logs

Record at least:

- Login success and failure
- Invitation create and accept
- Organization create, update, suspend
- Role assignment changes
- Event member assignment
- Workspace selection is optional; security-sensitive actions are required

Audit rows are append-only and tenant-aware.

### 10. Super Admin dashboard and planner management

Functional, not mock:

- Counts: planners, active planners, suspended planners, events, users
- Planner list with search, filter, pagination
- Create and edit planner
- Activate, deactivate, suspend
- Assign planner owner
- View planner users and events

Frontend: platform layout with sidebar, tables, dialogs, empty, loading, and error states.

### 11. Planner dashboard

Functional, not mock:

- Organization profile
- Team members and invitations
- Event list for the current planner, filtered by assignment rules
- Counts: events, members
- Registration and revenue widgets may show zero until later phases, labeled as not yet available rather than fake numbers

### 12. Tests

Backend tests:

- Auth success and failure
- Password reset token single use
- Session revocation
- TC-001 Planner A cannot access Planner B event
- TC-002 Event admin cannot access an unassigned event
- TC-003 Different roles in two events produce correct permissions
- Suspended organization access
- Permission denied responses
- Invitation acceptance

Frontend checks:

- Login and workspace selector
- Platform planner list
- Planner team page
- Unauthorized route handling

### 13. Documentation updates during Phase 1

- [API_DOCUMENTATION.md](API_DOCUMENTATION.md): implemented endpoints
- [DATABASE.md](DATABASE.md): actual migration notes
- [PROGRESS.md](PROGRESS.md)
- [CHANGELOG.md](../CHANGELOG.md)
- README local setup instructions

## Phase 1 API list

Auth:

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/verify-email`
- `POST /api/v1/auth/forgot-password`
- `POST /api/v1/auth/reset-password`
- `GET /api/v1/auth/sessions`
- `DELETE /api/v1/auth/sessions/{sessionId}`
- `POST /api/v1/auth/mfa/enroll`
- `POST /api/v1/auth/mfa/verify`

Workspaces:

- `GET /api/v1/workspaces`
- `POST /api/v1/workspaces/select`

Platform:

- `GET /api/v1/platform/dashboard`
- `GET /api/v1/platform/organizations`
- `POST /api/v1/platform/organizations`
- `GET /api/v1/platform/organizations/{orgId}`
- `PATCH /api/v1/platform/organizations/{orgId}`
- `POST /api/v1/platform/organizations/{orgId}/suspend`
- `POST /api/v1/platform/organizations/{orgId}/activate`
- `GET /api/v1/platform/organizations/{orgId}/users`
- `GET /api/v1/platform/organizations/{orgId}/events`

Organizations:

- `GET /api/v1/organizations/{orgId}`
- `PATCH /api/v1/organizations/{orgId}`
- `GET /api/v1/organizations/{orgId}/members`
- `POST /api/v1/organizations/{orgId}/invitations`
- `GET /api/v1/organizations/{orgId}/roles`
- `POST /api/v1/organizations/{orgId}/roles`
- `POST /api/v1/organizations/{orgId}/members/{userId}/roles`

Events foundation:

- `GET /api/v1/organizations/{orgId}/events`
- `POST /api/v1/organizations/{orgId}/events` stub create for membership testing
- `GET /api/v1/events/{eventId}`
- `GET /api/v1/events/{eventId}/members`
- `POST /api/v1/events/{eventId}/members`
- `POST /api/v1/events/{eventId}/members/{userId}/roles`

Audit:

- `GET /api/v1/platform/audit-logs`
- `GET /api/v1/organizations/{orgId}/audit-logs`

Invitations:

- `POST /api/v1/invitations/accept`

## Phase 1 frontend pages

- Login, forgot password, reset password, verify email, accept invitation
- Workspace selector
- Platform dashboard
- Platform planner list and planner detail
- Planner dashboard
- Planner organization profile
- Planner team and invitations
- Planner roles
- Event membership management shell

## Exit criteria

- Dockerized local stack runs
- Migrations create the Phase 1 schema
- Users can authenticate with cookie sessions
- Users can belong to multiple organizations and events
- Workspace selector works
- Backend authorization and tenant isolation tests pass
- Super Admin can manage planners with real data
- Planner dashboard shows real membership and event counts
- Documentation matches the implemented APIs

## After Phase 1

Provide:

- Completed features
- Database changes
- API endpoints
- Frontend pages
- Test results
- Known limitations
- Remaining tasks

Then wait before starting Phase 2.
