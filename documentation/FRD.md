# Eventora Functional Requirements Document

Product: Eventora  
Document type: Functional Requirements Document  
Version: 1.0  
Status: Product specification snapshot for architecture and development  
Date: 2026-12-20

This file is the persisted FRD snapshot used for implementation. Architecture decisions that refine the FRD are recorded in [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Product overview

Eventora is a centralized multi-tenant event management platform. A central company manages multiple event planning organizations. Each planner independently creates, customizes, and operates multiple events.

Each event can have its own microsite, branding, registration forms, packages, attendees, payments, speakers, schedules, sponsors, team permissions, tickets, QR codes, access points, scanners, meal management, photo gallery, AI face matching, and analytics.

### Objectives

1. Centralized management of multiple event planners
2. Independent planner event operations
3. Tenant isolation and role-based access control
4. Online and on-site registration
5. Configurable payments
6. Customizable digital and printable tickets
7. QR and RFID attendee identification
8. Access control for areas, meals, and restricted facilities
9. Universal attendee identity within each event
10. AI assistance for planning, experience, and operations
11. Real-time operational dashboards
12. Support for small events and large conferences

## 2. Platform hierarchy

```text
EVENTORA
  Central Company
    Super Admin
    Platform Administrators
    Event Planners / Organizations
      Planner Admin
      Planner Team Members
      Event
        Event Admin
        Event Team Members
        Attendees
        Speakers
        Sponsors
        Registrations
        Payments
        Tickets
        Access Points
```

Platform level controls planners, subscriptions, global templates, analytics, and system configuration.

Planner level is a tenant organization. One planner can manage multiple events.

Event level is an independent operational workspace. Event administrators do not automatically access other events of the same planner.

## 3. Universal attendee identity

Priority: critical.

An attendee is a person participating in an event. A registration is a booking or participation transaction. These are separate entities.

Rules:

- Every attendee has a unique identity within the event
- Multiple registrations can reference the same attendee
- Each companion is an independent attendee
- Each eligible participant receives an individual ticket and entitlements
- Attendee details can change without changing the internal ID
- Duplicate detection uses configurable matching rules
- Email and mobile numbers are not universally unique identifiers
- Merging is authorized and auditable
- Identity is event-scoped in the initial release

Recommended entities: attendees, attendee profiles, registrations, registration participants, tickets, attendee credentials, payments, entitlements, access scans, consents.

## 4. Roles and RBAC

Permission-based RBAC. Permissions live in the database. Custom roles, multiple roles, event-specific assignments, temporary assignments, activation, and activity logs are required.

Platform roles: Super Admin, Platform Admin, Finance Admin, Support Admin, Content Admin, Technical Admin

Planner roles: Planner Owner, Planner Admin, Planner Finance, Planner Manager, Planner Staff

Event roles: Event Owner, Event Admin, Registration Manager, Finance Manager, Check-in Manager, Counter Staff, Meal Manager, Speaker Manager, Sponsor Manager, Marketing Manager, Photographer, Media Manager, Report Viewer

A user may have different roles in different events.

## 5. Authentication and user management

Required: email/password login, email verification, password reset, secure sessions, MFA, account activation, login history, session termination.

Social login is optional and deferred.

After login, redirect by authorized workspace. Multiple workspaces use a selector. Backend requests independently validate user, tenant, event, and permissions.

## 6. Super Admin

Dashboard metrics include planners, events, registrations, attendees, subscription revenue, storage, and platform activity.

Planner management: create, edit, activate, suspend, archive, assign owners, view events, users, registrations, and revenue.

Event management: search, filter, view, suspend, publish or unpublish where policy permits, and review audit history.

Subscriptions: plans, limits, add-ons, trials, renewals, grace periods, invoices, coupons. Limits are enforced on the backend.

Global templates: microsites, email, confirmation, tickets, badges, forms, categories, AI prompts. Global templates do not overwrite customized event templates.

Integrations: email, SMS, WhatsApp, payments, storage, AI, maps, domains.

Security: audit logs, login activity, failed logins, tenant violations, API usage, job failures, webhook logs, health, backups.

Authorized support impersonation must be audited.

## 7. Planner workspace

Planner dashboard: events, registrations, attendees, revenue, pending payments, team activity, subscription usage.

Organization management: profile, branding, billing, team, custom roles, subscription.

Event creation wizard:

1. Basic information, including unique public slug
2. Theme and branding
3. Primary event admin through invitation
4. Additional configuration

Every event belongs to one planner, has at least one active owner or administrator, and has independent configuration. Deletion is soft delete or archive.

## 8. Microsite

Section-based builder with predefined themes. Sections include hero, about, highlights, speakers, agenda, sponsors, partners, registration, venue, gallery, FAQs, contact, and footer.

SEO: title, description, social image, slug, canonical URL, sitemap, indexing controls.

Public pages never expose private attendee or payment information.

Custom domains are a later higher-tier feature. Initial public URL pattern: `events.eventora.com/{event-slug}` or equivalent `/e/{slug}` route.

## 9. Registration

Types: online, spot, manual, group, invitation, complimentary, bulk, admin-created.

Packages: free, paid, paid plus companion, group, VIP, student, speaker, exhibitor, staff, custom.

Package configuration includes price, currency, quantity, dates, companion limits, tax, discounts, ticket template, visibility, and status.

Packages determine entitlements such as admission, meals, workshops, VIP, parking, certificates, and merchandise.

Dynamic form builder fields: text, email, phone, number, date, dropdown, radio, checkbox, textarea, file, image, multiple images, signature, heading, description, divider.

Forms support required fields, validation, conditional fields, multi-step flow, package-specific and companion-specific fields, preview, and versioning.

Online workflow: select package, complete form, identify attendee, add companions, apply discount, calculate total, pay, confirm, issue tickets, create entitlements, send confirmation.

Spot registration records the staff user who created it.

## 10. Registration import

Mandatory. Support Excel and CSV. Google Sheets and external APIs are later enhancements.

Workflow: upload, validate, preview, map columns, detect duplicates, correct mappings, download invalid rows, import valid rows, show progress and summary.

Imported records use universal attendee identity. External IDs are stored separately. Imported paid status is not treated as a verified gateway transaction. New Eventora QR credentials are generated; external QR codes are not assumed valid.

Import is idempotent, tenant-scoped, asynchronous for large files, and fully audited.

## 11. Attendee management

Profile includes identity, contact, company, photo, form responses, registrations, tickets, payments, check-in, access, meals, sessions, and consents.

Features: search, filter, edit, audited merge, export, notes, categories, reissue tickets, revoke credentials, view history.

Optional attendee portal: registrations, tickets, permitted profile updates, payments, gallery, feedback, certificates. Ticket transfer is a later feature.

## 12. Payments

Methods: gateway, bank transfer, UPI, cash, manual, complimentary.

Providers: Razorpay first, then Cashfree, PayU, Stripe, PayPal as adapters.

Organizer-owned gateway connections are supported where the provider allows it.

Payment states are separate from registration states. Complimentary registrations can be confirmed without payment.

Never expose secret keys. Verify webhooks or server-side status. Webhook processing is idempotent.

## 13. Tickets and confirmations

Each eligible participant receives an individual ticket with unique ID, attendee, registration, event, package, QR, and status.

Ticket designer: drag and drop, text, images, logo, QR, shapes, fonts, colors, layers, templates, preview, PNG and PDF export.

Issued tickets keep the template version used at issue time.

Confirmation designer supports dynamic variables such as attendee name, event name, registration ID, attendee ID, ticket ID, package, date, venue, and QR.

Delivery is logged with retry handling.

## 14. QR and RFID access control

One access engine for entry, VIP, workshops, exhibition, meals, and restricted areas.

Access points configure name, type, location, dates, times, capacity, scan limit, allowed packages, categories, rules, and status.

Credentials: QR, barcode, RFID, NFC where compatible, manual lookup. A credential identifies; the server decides entitlement.

Scan results: granted, denied, already used, invalid, revoked, not eligible, outside allowed time.

Every scan is recorded. Concurrent one-use consumption must succeed only once. Counters of the same access point share entitlements.

Offline scanning is a later enterprise feature. Until then, single-use validation is online. Offline scans must be reconciled before final attendance reports.

## 15. Meals and counters

Meal sessions configure date, time, location, eligible packages, scan limit, quantity, and counters. All counters share entitlement records.

Dashboards show eligible attendees, distributed meals, remaining entitlements, counter and package counts, time-wise consumption, and duplicate attempts.

## 16. Speakers, schedules, sponsors, exhibitors

Speakers: profile, biography, designation, organization, social links, session assignment, publish state.

Sessions: title, description, date, times, hall, speakers, capacity, attendance through the access engine.

Sponsors: categories, logos, websites, ordering.

Exhibitors: booths, staff, passes, booth QR, analytics.

## 17. Photos and AI face matching

Albums, bulk upload, videos, captions, photographer accounts, download permissions.

Face matching requires explicit consent, optional participation, retention, deletion, and withdrawal. It is never the sole admission mechanism.

## 18. Communications

Channels: email, SMS, WhatsApp, in-app.

Automated messages: confirmation, payment, reminders, schedule updates, ticket reissue, cancellation, certificates.

Delivery logs, retries, and unsubscribe preferences are required.

## 19. Team, tasks, finance, engagement

Team invitations, roles, counter assignment, activation.

Tasks: assignee, priority, due date, attachments, comments, status.

Finance: budgets, expenses, vendors, invoices, accommodation, transportation.

Post-event: feedback, certificates, later networking with consent.

## 20. Reports and analytics

Platform, planner, and event reports. Exports: CSV, Excel, PDF. Reports enforce permissions and tenant isolation. Large reports run asynchronously.

## 21. AI Copilot

Assistive module for content generation, registration analysis, attendance analysis, meal prediction, reports, and natural-language dashboard queries.

AI respects RBAC and tenant boundaries. Usage is tracked and limited. Sensitive or biometric data is not sent to external AI services without an authorized processing arrangement.

## 22. Business rules

- BR-001 Every event belongs to exactly one planner tenant
- BR-002 Every event has at least one active administrator
- BR-003 Users belong to planners or events through explicit assignments
- BR-004 Every event has independent configuration and branding
- BR-005 Every attendee has a unique identity within the event
- BR-006 Registrations reference attendee identities
- BR-007 Companions have individual attendee identities
- BR-008 Each eligible attendee receives an individual ticket
- BR-009 Every ticket has a unique identifier
- BR-010 QR codes contain non-guessable credentials, not personal information
- BR-011 Every access scan is recorded
- BR-012 One-time entitlements cannot be consumed more than once
- BR-013 Counters under the same access point share validation records
- BR-014 Payment confirmation is verified server-side
- BR-015 Refunds are recorded as financial transactions
- BR-016 Ticket revocation invalidates the admission credential
- BR-017 Sensitive administrative actions are audited
- BR-018 Event admins cannot access other tenants' events without authorization
- BR-019 Global templates do not overwrite event customization
- BR-020 Attendee profile changes do not destroy historical registration data
- BR-021 AI face matching requires consent
- BR-022 Event cancellation does not erase financial records
- BR-023 Offline scans are reconciled before final attendance reports
- BR-024 Subscription limits are validated by backend services
- BR-025 Event timestamps use the event timezone

## 23. Non-functional requirements

Security: authentication, authorization, tenant isolation, encryption, upload validation, rate limiting, webhook verification, audit logs, backups.

Performance targets, to be validated by load testing: dashboard under 3 seconds, registration form under 2 seconds, standard API under 500 ms, QR validation under 500 ms, ticket generation under 5 seconds.

Privacy: retention, consent, access control, export, deletion, biometric protection. India deployments must be reviewed against the Digital Personal Data Protection Act.

## 24. Acceptance tests

- TC-001 Planner A accessing Planner B event is denied
- TC-002 Event admin accessing an unassigned event is denied
- TC-003 Different roles in two events yield correct permissions
- TC-004 Online registration creates or matches attendee identity
- TC-005 Second registration can reuse existing identity
- TC-006 Companions receive individual identities
- TC-007 Paid package payment is verified
- TC-008 Free package completes without payment
- TC-009 Ticket generation creates unique ticket and QR credential
- TC-010 Entrance scan checks eligibility
- TC-011 Second scan of a one-use ticket is rejected
- TC-012 Same meal scanned at two counters grants only one consumption
- TC-013 Unauthorized package is denied at VIP lounge
- TC-014 Spot registration records staff identity
- TC-015 Profile image is associated with the attendee
- TC-016 Ticket template edits preserve issued ticket versions
- TC-017 Duplicate payment webhook does not double-process
- TC-018 Photo-matching consent withdrawal disables matching and applies deletion policy
- TC-019 Subscription limit exceeded is blocked by the backend
- TC-020 Scanner network loss applies offline policy without silently granting unverified access

## 25. Release classification

V1: tenancy, auth, RBAC, Super Admin, planner management, event creation, microsites, attendee identity, registration, forms, packages, companions, import, payments, tickets, QR check-in, badges, basic reports.

V2: RFID, advanced access, meals, counters, live dashboards, speakers, sponsors, photos, face matching, advanced analytics.

V3: AI Copilot, advanced finance, white-label, custom domains, mobile apps, offline operations, enterprise integrations.

## 26. Non-negotiable principles

1. Multi-tenant from day one
2. RBAC on the backend
3. Universal attendee identity within an event
4. Registration is not an attendee
5. One ticket per participant
6. Universal access engine
7. Independent event configuration
8. Auditable financial operations
9. Privacy-first AI
10. Modular monolith first
