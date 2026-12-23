# Changelog

All notable changes to Eventora are recorded in this file.

## [Unreleased]

### Added

- Approved technical architecture for the Eventora modular monolith.
- Functional requirements snapshot.
- Database design, API module breakdown, development roadmap, coding standards, and progress checklist.
- Phase 1 foundation: FastAPI, Next.js, PostgreSQL, Redis, Alembic, cookie sessions, invitations, hierarchical RBAC, workspaces, Super Admin planner management, and planner dashboards.
- Phase 1 tenant isolation tests.
- Phase 2 event management: creation wizard, settings, branding, microsite themes, section builder, public event pages, and SEO metadata.
- Phase 2 tenant isolation tests for branding and microsite access.
- Redesigned planner, platform, and event shells with Eventora typography and color tokens.
- Phase 3 registration: event-scoped attendee identity, packages, versioned forms, public and admin registration, duplicate review, and CSV/Excel import.
- Phase 4 payments and tickets: payment setup, Razorpay and offline methods, verification, refunds, reconciliation, QR tickets, ticket and confirmation designers, private registration page, and email delivery log. See `documentation/PHASE_4.md`.
- Phase 5 on-site operations: desk registration with walk-in payment, attendee lookup, QR check-in with duplicate prevention, live dashboard, attendee photos, badge designer and printing. See `documentation/PHASE_5.md`.
- Phase 6 access and meals: access points with shared per-person entitlements, counters, time windows and capacity, scanner device pairing, RFID cards, live access counts, scan reversal, and a log for offline scans. See `documentation/PHASE_6.md`.
- Phase 7 advanced event features: speakers and schedule with attendance, sponsors, partners and exhibitors with booth passes and QR, photo gallery, consent-based face matching run locally, certificates with verification, and feedback. See `documentation/PHASE_7.md`.

### Changed

- Backend tests use Redis database 15 (`TEST_REDIS_URL`), so running them no longer logs out local users.
- A registration with a balance can no longer be confirmed without a recorded payment.

### Security

- The public registration response returns participant names and codes only, not full matched profiles.
- Public registration ignores import identifiers and keeps idempotency keys in a separate namespace.

### Notes

- Razorpay and SMTP have not been verified against live services.
