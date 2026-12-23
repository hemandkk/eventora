# Phase 4 — Payments and tickets

Migration: `1375c7c2ae5e_phase4_payments_tickets` (revises `d4b9e2f13c58`).

## What works

- Per-event payment setup: Razorpay, UPI, bank transfer, cash. Manual is admin-only.
- Gateway secrets and bank details are encrypted at rest and secrets are never returned.
- Offline payments: submit, attach a receipt, verify or reject, refund (full or partial), reconcile.
- Razorpay: order, checkout signature check, server-side payment lookup, signed and idempotent webhooks, refunds, gateway reconciliation.
- One ticket and one QR credential per participant on confirmation. Reissue and revoke.
- Ticket designer (text, images, QR, shapes, layers) with immutable versions, PNG and PDF export.
- Confirmation designer with variables, PDF download, email and delivery log.

## Rules

- `app/modules/registrations/lifecycle.py` is the only place a registration is confirmed or cancelled.
- A registration with a balance cannot be confirmed without a verified payment.
- Seats are taken at confirmation, not at checkout. A payment that arrives after sell-out is waitlisted and listed under "Needs attention".
- Paid public registrations on approval-required events go to `pending_approval` after payment.
- Offline refunds only record money the organizer returned elsewhere.
- QR payloads are opaque tokens derived from the credential ID. Only their hash is stored.
- Registrants reach their page with a private link. The token is in the URL fragment and sent as `X-Registration-Token`.
- Imported registrations get tickets but no email.

## Configuration

- `APP_SECRET_KEY` derives QR tokens and private links. Changing it invalidates every issued QR code and link.
- `MFA_ENCRYPTION_KEY` (or the app secret when empty) encrypts gateway secrets.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`. Without `SMTP_HOST`, mail is logged.
- Razorpay webhook URL: `<api>/api/v1/webhooks/payments/razorpay`. Subscribe to `payment.authorized`, `payment.captured`, `payment.failed`, `order.paid`, `refund.processed`, `refund.failed`.

## Permissions

New: `payment.configure`, `ticket.design`. Planner admins can view payments and manage tickets; verifying and refunding stay with the owner and finance roles.

## Known limits

- Razorpay is tested with a stubbed gateway only. Real test keys, the checkout window, and webhook delivery have not been exercised.
- SMTP delivery has not been exercised. Email is sent right after the database commit, inside the request; failures are retried by hand.
- Tickets and PDFs use one built-in Latin font. Other scripts and font choice are not supported yet.
- PDFs are image-based, so their text is not selectable.
- Package tax and discounts are not calculated.
- Cashfree, PayU, Stripe, and PayPal adapters are not built.
