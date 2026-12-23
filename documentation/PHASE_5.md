# Phase 5 — On-site operations

Exit criterion: staff can register attendees at the venue, print badges, and check attendees in.

## What was built

| Area | Page | Notes |
| --- | --- | --- |
| Spot registration and walk-in payment | `/events/{id}/desk` | Cash, UPI, bank transfer, or manual. Records the staff member who registered the person. |
| Attendee lookup | `/events/{id}/desk` | Name, email, phone, attendee, ticket, or registration code. Contact details are masked. |
| Check-in | `/events/{id}/check-in` | Camera QR scan, typed ticket code, or a handheld scanner that types into the field. |
| Live dashboard | `/events/{id}/live` | Arrivals by package and gate, walk-ins, denied scans, venue collections. Refreshes every 5 seconds. |
| Badges | `/events/{id}/badge-designer`, desk | Versioned layout with QR and photo; PDF with one badge per page. Each print is logged. |

## Check-in rules

- A scan is granted only for an active ticket, on a confirmed registration, whose package has an admission entitlement.
- One person is admitted once. Reissuing a ticket does not allow a second entry.
- Every attempt is logged with its result: `granted`, `already_used`, `revoked`, `not_eligible`, or `invalid`.
- Resending a scan with the same idempotency key returns the original answer.
- Simultaneous scans of one ticket grant exactly one entry.
- Without a server answer the screen shows "Not checked in" and offers a retry. Nothing is granted offline.
- Undoing a check-in needs a reason and the `access.undo` permission.

## Permissions

New: `registration.spot`, `payment.collect`, `access.undo`, `badge.print`, `badge.design`. They are added by the seed that runs at API startup.

A payment a registrant has already submitted and that awaits verification blocks collection at the desk, so the same money is not recorded twice.

## Limits

- No check of the allowed entry time window.
- Access points, counters, enrolled scanner devices, meals, RFID, and offline scanning belong to later phases.
- The camera needs a secure context: `localhost` or HTTPS. A phone opening the app over plain HTTP on the LAN cannot use it.
- Camera scanning and printing on a physical badge printer have not been tested on hardware.
- Badge and ticket fonts cover Latin text only.

## Verification

- `backend/tests/test_phase5.py`: TC-010, TC-011, TC-014, TC-015, retry safety for TC-020, concurrent scans, role limits, tenant isolation.
- Browser: walk-in with a companion and cash payment, photo upload, badge PDF, desk and scanner check-in, repeat and invalid scans, live dashboard, both designers.
