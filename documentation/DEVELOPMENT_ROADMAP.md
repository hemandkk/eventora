# Eventora Development Roadmap

Status: Approved  
Version: 1.0  
Date: 2026-12-20

Develop incrementally. Do not start a later phase until the previous phase meets its exit criteria. Update this roadmap, [PROGRESS.md](PROGRESS.md), and [CHANGELOG.md](../CHANGELOG.md) as work completes.

## Delivery model

Each phase delivers:

- Database migrations
- Backend APIs
- Frontend pages
- Frontend and backend integration
- Tests, including tenant isolation and permission checks
- Documentation updates

Mock dashboards and hardcoded production data are not acceptable completion criteria.

## V1 production slice

V1 is Phases 1–5:

- Super Admin and planner organizations
- Multi-tenant authentication and RBAC
- Event creation and microsites
- Universal attendee identity and registration, including import
- Payments, tickets, and confirmations
- Spot registration, QR check-in, and badges
- Basic reports required by those modules

V2 is Phases 6–7. V3 is Phase 8.

## Phase 0 — Architecture and documentation

Status: documentation persisted; Phase 1 task breakdown written.

Deliverables:

- Architecture pack
- FRD snapshot
- Database design
- API module breakdown
- Coding standards
- Progress checklist
- Phase 1 task breakdown

Exit: Phase 1 task breakdown accepted. No application code in Phase 0.

## Phase 1 — Foundation

Scope:

- Project initialization
- Next.js and FastAPI setup
- PostgreSQL, SQLAlchemy, Alembic
- Redis
- Authentication and sessions
- Users, invitations, verification, password reset
- Organizations and tenants
- Hierarchical RBAC
- Planner membership
- Event membership foundation
- Workspace selector
- Audit logs
- Super Admin planner management
- Planner dashboard with real data

Exit criteria:

- A user can belong to multiple organizations and events
- A user can access only authorized workspaces
- TC-001, TC-002, and TC-003 pass

Detailed tasks: [PHASE_1.md](PHASE_1.md)

## Phase 2 — Event management

Scope:

- Planner event list and creation wizard
- Event settings and branding
- Microsite themes
- Section-based microsite builder
- Public event pages
- SEO metadata

Exit: a planner can create and publish an independent event website.

## Phase 3 — Registration and attendees

Scope:

- Universal attendee identity
- Attendee management
- Registration packages and entitlements
- Versioned dynamic form builder
- Online, group, companion, complimentary, and admin registration
- Duplicate detection and review
- Registration dashboard
- Excel and CSV import, column mapping, validation, history, and idempotent retry

Exit: an attendee can register, add companions, and receive individual identities without unnecessary duplicates. Imported records use the same identity model.

## Phase 4 — Payments and tickets

Scope:

- Event payment settings
- Razorpay integration
- Manual, cash, UPI, and bank transfer
- Payment verification, rejection, refunds, reconciliation
- Ticket generation and opaque QR credentials
- Ticket designer and confirmation designer
- Email notifications

Exit: an attendee can complete registration, pay, receive an individual ticket, and download a confirmation.

## Phase 5 — On-site registration

Scope:

- Spot registration
- Walk-in payments
- QR check-in
- Badge printing
- Scanner dashboard
- Attendee lookup
- Duplicate check-in prevention

Exit: staff can register attendees at the venue, print badges, and check attendees in.

## Phase 6 — Access and meal management

Scope:

- Access point configuration
- Access rules and entitlements
- Counter management
- Multiple scanners
- Meal sessions
- Shared entitlement consumption
- Live counting
- RFID integration
- Offline scanning foundation

Exit: multiple counters validate attendees against shared entitlements without granting duplicate one-use access.

## Phase 7 — Advanced event features

Scope:

- Speakers and schedules
- Sponsors and exhibitors
- Photo gallery and photographer accounts
- Consent-based AI face matching
- Certificates
- Feedback

Exit: an organizer can manage program, partners, photography, and attendee engagement.

## Phase 8 — Enterprise features

Scope:

- AI Copilot
- Advanced analytics
- Event budgeting and vendors
- Subscription management and backend limit enforcement
- Custom domains
- White-label
- Public APIs and webhooks
- External registration connectors
- Offline scanning

Exit: Eventora can support commercial SaaS operations and enterprise customers.

## Phase gating

- Phase 1 starts only after [PHASE_1.md](PHASE_1.md) is accepted
- Later phases start only after the previous phase exit criteria pass
- Architecture changes are documented before implementation
