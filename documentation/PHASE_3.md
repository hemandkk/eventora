# Eventora Phase 3 — Registration and attendees

Status: Implemented  
Version: 1.0  
Date: 2026-12-21

Phase 3 adds event-scoped attendee identity, packages, versioned forms, registration, duplicate review, and CSV/Excel import.

## Goal

An attendee can register, add companions, and receive individual identities without unnecessary duplicates. Imported records use the same identity model.

## Delivered

- Event-scoped attendee records with codes, profiles, notes, consents, and export
- Identity matching: name plus email or phone reuses an existing attendee; name alone never merges
- Uncertain same-email or same-phone matches create a new attendee and enter the review queue
- Authorized merge with audit history
- Default free package, admission entitlement, and published registration form when an event is created
- Package catalog with companion and group limits
- Versioned form drafts and publish
- Public, group, companion, complimentary, and admin registration
- Free and complimentary registrations confirm without a payment row
- Paid packages remain `pending_payment` until Phase 4
- Registration dashboard counts
- CSV and XLSX import with guessed mapping, history, invalid-row download, and idempotent retry
- Public page `/e/{slug}/register`

## Identity rules

- Email and phone are matching signals, not unique keys
- Strong reuse requires the same name plus the same email or phone
- Companions receive their own attendee identities
- A registration is a booking, not a person

## Out of scope

- Payments, invoices, and refunds
- Tickets and QR credentials
- Spot registration and check-in
- Object storage uploads
- Phase 4 work

## Verification

- Backend tests cover TC-004, TC-005, TC-006, TC-008, import idempotency, and tenant isolation
- Public registration stays closed until a planner opens it in event settings
