# Eventora API Documentation

Status: Approved module design  
Version: 1.0  
Date: 2026-12-20

This document defines API conventions and the module breakdown. Endpoint-level OpenAPI details are added as each module is implemented. Until Phase 1 starts, no endpoints exist.

## Conventions

- Base path: `/api/v1`
- JSON request and response bodies
- Authentication for management APIs: HttpOnly session cookie
- CSRF protection for cookie-authenticated browser calls
- Public microsite and registration endpoints are unauthenticated and rate-limited
- Payment webhooks are unauthenticated, signature-verified, and idempotent
- List endpoints are paginated
- Errors use a consistent envelope with `code`, `message`, and `request_id`
- Timestamps are ISO-8601 UTC
- Clients may send organization or event IDs; the server validates membership and ownership

## Authorization

Every management endpoint:

1. Requires a valid session
2. Resolves the current workspace from the server-side session
3. Checks organization and event membership
4. Checks the required permission
5. Checks resource ownership

Frontend permission checks never replace these rules.

## Module breakdown

### Auth — `/api/v1/auth`

- Login, logout, current session
- Email verification
- Forgot and reset password
- MFA enrollment and challenge
- Session list and revocation
- Login history

### Workspaces — `/api/v1/workspaces`

- List accessible workspaces
- Select active workspace

### Platform — `/api/v1/platform`

- Planner management
- Platform event oversight
- Subscription plans
- Global templates
- Provider settings
- Audit and health

### Organizations — `/api/v1/organizations`

- Organization profile
- Members and invitations
- Custom planner roles

### Events — `/api/v1/events`

- Event CRUD and creation wizard
- Settings and branding
- Event members and roles

### Microsites — `/api/v1/microsites` and public `/api/v1/public/events/{slug}`

- Themes, pages, sections
- Public published microsite read

### Attendees — `/api/v1/events/{eventId}/attendees`

- Search, profile, update
- Duplicate review and merge
- Consents and export

### Packages, forms, registrations, imports

- `/api/v1/events/{eventId}/packages`
- `/api/v1/events/{eventId}/forms`
- `/api/v1/events/{eventId}/registrations`
- `/api/v1/events/{eventId}/imports`
- Public registration under `/api/v1/public/events/{slug}/registrations`

### Payments

- `/api/v1/events/{eventId}/payments`
- `/api/v1/events/{eventId}/payment-settings`
- `/api/v1/webhooks/payments/{provider}`

### Tickets and confirmations

- `/api/v1/events/{eventId}/tickets`
- `/api/v1/events/{eventId}/ticket-templates`
- `/api/v1/events/{eventId}/confirmations`

### Access control

- `/api/v1/events/{eventId}/access-points`
- `/api/v1/events/{eventId}/counters`
- `/api/v1/events/{eventId}/credentials`
- `/api/v1/events/{eventId}/scans`
- `/api/v1/events/{eventId}/devices`
- Scanner runtime under `/api/v1/scanner`

### Meals, program, media, operations

- Meals, speakers, sessions, sponsors, exhibitors
- Photos and face-match
- Notifications and campaigns
- Tasks, finance, reports, AI, subscriptions

## Phase 1 endpoints

Phase 1 implements auth, workspaces, platform planner management, organizations, RBAC, invitations, audit logs, and event membership foundation. The exact route list is in [PHASE_1.md](PHASE_1.md). Implemented routes will be copied into this document with request and response schemas.

## Idempotency

Required for:

- Public and staff registration checkout
- Payment webhooks
- Access scans
- Import job retries

Clients send `Idempotency-Key`. The server stores the key with tenant and event scope.

## Public versus private data

Public event APIs return published microsite content only. They never return attendee lists, payment records, credentials, or internal notes.
