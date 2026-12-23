# Phase 6 — Access and meal management

Exit criterion: multiple counters validate attendees against shared entitlements without granting duplicate one-use access.

## What was built

| Area | Page | Notes |
| --- | --- | --- |
| Access points and meals | `/events/{id}/access` | Kind, location, opening window, total capacity, uses per package, counters, and per-person overrides. |
| Staff scanning | `/events/{id}/check-in` | "Scanning at" selects the main entrance or an access point, and a counter. |
| Scanner devices | `/events/{id}/scanners`, `/scanner` | A one-time 8-character code (10 minutes) pairs a device for 24 hours. Revocable. |
| RFID cards | `/events/{id}/desk` | Links a card number to a ticket. Keyboard-wedge readers type into the scan field. |
| Live counts | `/events/{id}/live` | Served, people, still entitled, repeats, denials, by counter, package, and hour. Refreshes every 5 seconds. |

## Scan rules

- A scan is granted only for an active ticket on a confirmed registration, at an open access point, inside its time window, with a use left and capacity left.
- One consumption row exists per access point and person, shared by every counter. It is locked while a scan is decided.
- Reissuing a ticket does not reset the count.
- Results: `granted`, `already_used`, `revoked`, `not_eligible`, `invalid`, `outside_time`, `capacity_full`, `not_verified`.
- Resending a scan with the same idempotency key returns the original answer.
- Reversing a granted scan gives the use back. It needs a reason and `access.undo`. The scan row is not changed.
- Main-entrance check-in is separate. Access points do not require it first.

## Offline foundation

Without a connection, a scan screen shows "Not verified" and keeps the code on the device. "Send to log" records these as `not_verified`. They grant and consume nothing. Deciding scans offline belongs to Phase 8.

## Permissions

New: `access.configure` (planner owner and admin, event owner and admin, meal manager). Meal managers also get `access.undo`. Linking a card needs `registration.spot`.

## Differences from the approved architecture

- Entitlement rows are created on first use, not expanded when a registration is confirmed. Rule changes therefore apply at once.
- Meals are access points of kind `meal`. There are no `meal_types` or `meal_sessions` tables.
- A device is bound to an access point and counter on `scanner_devices`. There is no `scanner_assignments` table.
- Access rules decide eligibility by package. Package entitlements still govern main-entrance admission.

## Limits

- Staff are not assigned to counters. Only a device can be bound to one.
- A paired device keeps working until it is revoked or its 24 hours end, even if the person who paired it loses their role.
- Exits are not tracked, so capacity counts uses granted, not people present.
- Unsent offline scans keep raw ticket or card codes in the device's browser storage.
- The camera needs `localhost` or HTTPS.
- Opening times are entered in the browser's time zone.
- RFID readers, scanner phones, and camera scanning have not been tested on hardware.

## Verification

- `backend/tests/test_phase6.py`: TC-012, TC-013, reversal, reissue, override, live counts, time window, capacity, closed point, concurrent counters, scanner pairing and revocation, RFID, offline log, tenant isolation.
- Browser: a meal with two counters (granted at one, refused at the other), offline scan and send, device pairing, RFID card linking and scanning, live counts, reversal. The override form was not tried in the browser.
