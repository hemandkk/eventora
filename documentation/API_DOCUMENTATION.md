# Eventora API Documentation

Status: Phase 7 endpoints implemented  
Version: 1.7  
Date: 2026-12-23

This document defines API conventions, the module breakdown, and the Phase 1 through Phase 7 routes that exist today. Later modules are added here as they are implemented.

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

Under `/api/v1/events/{eventId}`:

- `GET|PUT /payment-settings` (`payment.configure`)
- `GET /payments` with totals and issues (`payment.view`); `POST /payments` records a received payment (`payment.verify`)
- `POST /payments/{id}/verify|reject|reconcile` (`payment.verify`)
- `POST /payments/{id}/refunds` (`payment.refund`)
- `GET /payments/{id}/receipts/{receiptId}` (`payment.view`)

`POST /api/v1/webhooks/payments/razorpay` is signed with the event's webhook secret.

### Public registration page

Under `/api/v1/public/registrations/{registrationId}`, all requiring `X-Registration-Token` (returned by public registration and in the confirmation email):

- `GET /` status, payment options, tickets
- `POST /payments`, `POST /payments/razorpay/verify`, `POST /payments/{id}/receipt`
- `GET /tickets/{ticketId}?format=pdf|png`, `GET /confirmation.pdf`

### Tickets and confirmations

Under `/api/v1/events/{eventId}`:

- `GET /tickets`, `GET /tickets/{id}/download`, `POST /tickets/generate-missing`
- `POST /tickets/{id}/reissue|revoke`, `POST /registrations/{id}/tickets`
- `GET|POST /ticket-templates`, `PUT /ticket-templates/{id}`, `POST /ticket-templates/preview`
- `GET|PUT /confirmation-template`, `POST /confirmation-template/preview`
- `GET /notifications`, `POST /notifications/{id}/retry`

### On-site operations

Under `/api/v1/events/{eventId}`:

| Route | Permission |
| --- | --- |
| `GET /onsite/options` | `registration.spot` |
| `GET /onsite/lookup?q=` | `access.scan` |
| `POST /onsite/registrations` | `registration.spot`, plus `payment.collect` when a payment is included |
| `POST /onsite/registrations/{id}/payments` | `payment.collect` |
| `PUT /onsite/attendees/{attendeeId}/photo` | `registration.spot` |
| `GET /onsite/attendees/{attendeeId}/photo` | `access.scan` |
| `POST /check-ins/scan` | `access.scan` |
| `POST /check-ins/{id}/undo` | `access.undo` |
| `GET /check-ins/dashboard` | `access.report`; collections also need `payment.view` |
| `GET\|PUT /badge-template`, `POST /badge-template/preview` | `badge.design` |
| `POST /badges/print` | `badge.print` |

`POST /check-ins/scan` takes `code`, `station`, and `idempotency_key` in the body and answers 200 for denied scans too; read `result`. `POST /onsite/registrations` accepts an `Idempotency-Key` header.

### Access control

Under `/api/v1/events/{eventId}`:

| Route | Permission |
| --- | --- |
| `GET /access-points` | `access.scan` |
| `POST /access-points`, `PUT /access-points/{id}` | `access.configure` |
| `POST /access-points/{id}/counters`, `PUT /access-points/{id}/counters/{counterId}` | `access.configure` |
| `PUT /access-points/{id}/overrides` | `access.configure` |
| `POST /access-points/{id}/scan`, `POST /access-scans/unverified` | `access.scan` |
| `POST /access-scans/{id}/reverse` | `access.undo` |
| `GET /access-live` | `access.report` |
| `PUT /tickets/{ticketId}/card` | `registration.spot` |
| `GET\|POST /scanners`, `POST /scanners/{id}/code\|revoke` | `access.configure` |

Scanner runtime under `/api/v1/scanner`. These use a device bearer token, not the session cookie:

- `POST /pair` exchanges a pairing code for a token (10 attempts per minute per address)
- `GET /me`, `POST /scan`, `POST /unverified`
- `GET /attendees/{attendeeId}/photo`, only for people that device has scanned

Scan routes take `code` and `idempotency_key` and answer 200 for denied scans too; read `result`.

### Program, partners, media, engagement

Under `/api/v1/events/{eventId}`:

| Route | Permission |
| --- | --- |
| `GET /program`, `GET /partners`, `GET /images/{kind}/{id}` | `event.view` |
| `POST\|PUT /speakers`, `POST\|PUT /sessions` | `program.manage` |
| `POST\|PUT /sponsors`, `POST\|PUT /exhibitors`, `POST /exhibitors/{id}/passes`, `DELETE /exhibitor-passes/{id}` | `partner.manage` |
| `DELETE /program-items/{kind}/{id}`, `PUT /images/{kind}/{id}` | the manage permission for that kind |
| `GET /albums`, `GET /albums/{id}/photos`, `GET /photos/{id}` | `photo.upload` or `photo.manage` |
| `POST /albums/{id}/photos` | `photo.upload` |
| `DELETE /photos/{id}` | own photo, or `photo.manage` |
| `POST\|PUT\|DELETE /albums`, `PUT /face-matching` | `photo.manage` |
| `GET\|PUT /certificates` | `certificate.manage` |
| `GET\|POST\|PUT\|DELETE /feedback-forms` | `feedback.manage` |

Public, under `/api/v1/public`:

- `GET /events/{slug}/images/{kind}/{id}`, `GET /events/{slug}/gallery`, `GET /events/{slug}/photos/{id}`
- `POST /events/{slug}/booths/{code}/visit`
- `GET /certificates/{code}`

Attendee area, under `/api/v1/public/registrations/{id}` with `X-Registration-Token`:

- `GET /experience`, `GET /photos/{photoId}`
- `POST /face`, `DELETE /face/{participantId}`
- `GET /certificates/{participantId}`, `POST /feedback/{formId}`

The public event payload now includes `program` with the published entries.

### Operations

- Notifications and campaigns
- Tasks, finance, reports, AI, subscriptions

## Implemented Phase 1 and Phase 2 endpoints

These routes exist and are covered by the OpenAPI schema at `/docs`.

Auth:

- `GET /api/v1/auth/csrf`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/verify-email`
- `POST /api/v1/auth/forgot-password`
- `POST /api/v1/auth/reset-password`
- `GET /api/v1/auth/sessions`
- `DELETE /api/v1/auth/sessions/{session_id}`
- `POST /api/v1/auth/mfa/enroll`
- `POST /api/v1/auth/mfa/verify`

Workspaces:

- `GET /api/v1/workspaces`
- `POST /api/v1/workspaces/select`

Platform:

- `GET /api/v1/platform/dashboard`
- `GET /api/v1/platform/organizations`
- `POST /api/v1/platform/organizations`
- `GET /api/v1/platform/organizations/{org_id}`
- `PATCH /api/v1/platform/organizations/{org_id}`
- `POST /api/v1/platform/organizations/{org_id}/suspend`
- `POST /api/v1/platform/organizations/{org_id}/activate`
- `GET /api/v1/platform/organizations/{org_id}/users`
- `GET /api/v1/platform/organizations/{org_id}/events`
- `GET /api/v1/platform/audit-logs`

Organizations:

- `GET /api/v1/organizations/{org_id}`
- `PATCH /api/v1/organizations/{org_id}`
- `GET /api/v1/organizations/{org_id}/dashboard`
- `GET /api/v1/organizations/{org_id}/members`
- `POST /api/v1/organizations/{org_id}/invitations`
- `GET /api/v1/organizations/{org_id}/roles`
- `POST /api/v1/organizations/{org_id}/roles`
- `POST /api/v1/organizations/{org_id}/members/{user_id}/roles`
- `GET /api/v1/organizations/{org_id}/audit-logs`

Events:

- `GET /api/v1/organizations/{org_id}/events`
- `POST /api/v1/organizations/{org_id}/events`
- `GET /api/v1/events/{event_id}`
- `PATCH /api/v1/events/{event_id}`
- `GET /api/v1/events/{event_id}/settings`
- `PATCH /api/v1/events/{event_id}/settings`
- `GET /api/v1/events/{event_id}/branding`
- `PATCH /api/v1/events/{event_id}/branding`
- `POST /api/v1/events/{event_id}/publish`
- `POST /api/v1/events/{event_id}/unpublish`
- `GET /api/v1/events/{event_id}/members`
- `POST /api/v1/events/{event_id}/members`
- `POST /api/v1/events/{event_id}/members/{user_id}/roles`

Microsites:

- `GET /api/v1/microsite-themes`
- `GET /api/v1/events/{event_id}/microsite`
- `POST /api/v1/events/{event_id}/microsite/pages`
- `PATCH /api/v1/events/{event_id}/microsite/pages/{page_id}`
- `PUT /api/v1/events/{event_id}/microsite/pages/{page_id}/sections`
- `GET /api/v1/public/events/{slug}`
- `GET /api/v1/public/events/{slug}/pages/{page_slug}`
- `GET /api/v1/public/sitemap`

Event creation accepts wizard fields including `slug`, `theme_code`, optional `admin_email`, venue, location, visibility, and contact details. Publishing sets status to `published` and makes a private event public. Public microsite reads return published `public` or `unlisted` events only. Draft, unpublished, and private events return 404.

Attendees:

- `GET /api/v1/events/{event_id}/attendees`
- `POST /api/v1/events/{event_id}/attendees`
- `GET /api/v1/events/{event_id}/attendees/export`
- `GET /api/v1/events/{event_id}/attendees/matches`
- `POST /api/v1/events/{event_id}/attendees/matches/{match_id}`
- `POST /api/v1/events/{event_id}/attendees/merge`
- `GET /api/v1/events/{event_id}/attendees/{attendee_id}`
- `PATCH /api/v1/events/{event_id}/attendees/{attendee_id}`
- `POST /api/v1/events/{event_id}/attendees/{attendee_id}/notes`
- `POST /api/v1/events/{event_id}/attendees/{attendee_id}/consents`

Registration:

- `GET /api/v1/events/{event_id}/packages`
- `POST /api/v1/events/{event_id}/packages`
- `PATCH /api/v1/events/{event_id}/packages/{package_id}`
- `GET /api/v1/events/{event_id}/forms`
- `PUT /api/v1/events/{event_id}/forms`
- `POST /api/v1/events/{event_id}/forms/publish`
- `GET /api/v1/events/{event_id}/registration-dashboard`
- `GET /api/v1/events/{event_id}/registrations`
- `POST /api/v1/events/{event_id}/registrations`
- `GET /api/v1/events/{event_id}/registrations/{registration_id}`
- `PATCH /api/v1/events/{event_id}/registrations/{registration_id}`
- `GET /api/v1/public/events/{slug}/registration`
- `POST /api/v1/public/events/{slug}/registrations`

Imports:

- `GET /api/v1/events/{event_id}/imports`
- `POST /api/v1/events/{event_id}/imports`
- `GET /api/v1/events/{event_id}/imports/{job_id}`
- `PATCH /api/v1/events/{event_id}/imports/{job_id}`
- `POST /api/v1/events/{event_id}/imports/{job_id}/run`
- `GET /api/v1/events/{event_id}/imports/{job_id}/invalid`

Public registration requires a published public or unlisted event with registration open. Free and complimentary registrations confirm immediately. Paid packages remain `pending_payment` until Phase 4.

Users and invitations:

- `PATCH /api/v1/users/me`
- `GET /api/v1/users/me/permissions`
- `POST /api/v1/invitations/accept`

Mutating browser calls require an `X-CSRF-Token` header matching the `eventora_csrf` cookie. The session cookie is `eventora_session` and is HttpOnly.

## Idempotency

Required for:

- Public and staff registration checkout
- Payment webhooks
- Access scans
- Import job retries

Clients send `Idempotency-Key`. The server stores the key with tenant and event scope.

## Public versus private data

Public event APIs return published microsite content only. They never return attendee lists, payment records, credentials, or internal notes.
