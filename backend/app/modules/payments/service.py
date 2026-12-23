import hashlib
import json
import uuid
from decimal import Decimal
from urllib.parse import urlencode

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.security import decrypt_secret, encrypt_secret, utcnow
from app.integrations.payments import razorpay
from app.models import (
    AttendeeProfile,
    Event,
    EventPaymentSettings,
    Payment,
    PaymentGatewayConnection,
    PaymentReceipt,
    Refund,
    Registration,
    User,
    WebhookEvent,
)
from app.modules.audit.service import write_audit
from app.modules.microsites.service import get_settings as get_event_settings
from app.modules.payments.schemas import (
    CheckoutRequest,
    PaymentSettingsWrite,
    RazorpayVerify,
    RecordPayment,
    RefundRequest,
)
from app.modules.registrations import lifecycle
from app.modules.tickets import render

# Money has been received for payments in these states.
SETTLED = ("paid", "refund_pending", "partially_refunded", "refunded")
OPEN = ("initiated", "pending", "authorized")
PROVIDER = "razorpay"
RECEIPT_TYPES = {
    "image/png": b"\x89PNG",
    "image/jpeg": b"\xff\xd8\xff",
    "application/pdf": b"%PDF",
}
MAX_RECEIPT_BYTES = 2 * 1024 * 1024


def _tenant(event: Event) -> dict:
    return {"organization_id": event.organization_id, "event_id": event.id}


def _audit(db: Session, event: Event, actor: User | None, action: str, resource_id, **metadata):
    write_audit(
        db,
        action=action,
        resource_type="payment",
        actor_user_id=actor.id if actor else None,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(resource_id),
        metadata=metadata or None,
    )


def minor_units(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


# Settings


def _settings_row(db: Session, event: Event) -> EventPaymentSettings | None:
    return db.scalar(select(EventPaymentSettings).where(EventPaymentSettings.event_id == event.id))


def _connection(db: Session, event_id: uuid.UUID) -> PaymentGatewayConnection | None:
    return db.scalar(
        select(PaymentGatewayConnection).where(
            PaymentGatewayConnection.event_id == event_id,
            PaymentGatewayConnection.provider == PROVIDER,
        )
    )


def _secrets(connection: PaymentGatewayConnection) -> dict:
    return json.loads(decrypt_secret(connection.credentials_encrypted))


def _bank(row: EventPaymentSettings | None) -> dict | None:
    if row and row.bank_details_encrypted:
        return json.loads(decrypt_secret(row.bank_details_encrypted))
    return None


def serialize_settings(db: Session, event: Event) -> dict:
    row = _settings_row(db, event)
    connection = _connection(db, event.id)
    gateway = None
    if connection:
        stored = _secrets(connection)
        gateway = {
            "mode": connection.mode,
            "key_id": connection.key_id,
            "is_active": connection.is_active,
            "has_key_secret": bool(stored.get("key_secret")),
            "has_webhook_secret": bool(stored.get("webhook_secret")),
        }
    return {
        "enabled_methods": row.enabled_methods if row else [],
        "upi_id": row.upi_id if row else None,
        "upi_payee_name": row.upi_payee_name if row else None,
        "bank": _bank(row),
        "instructions": row.instructions if row else None,
        "razorpay": gateway,
        "webhook_path": "/api/v1/webhooks/payments/razorpay",
    }


def save_settings(db: Session, event: Event, payload: PaymentSettingsWrite, actor: User) -> dict:
    row = _settings_row(db, event)
    if row is None:
        row = EventPaymentSettings(**_tenant(event), enabled_methods=[])
        db.add(row)
    row.enabled_methods = sorted(set(payload.enabled_methods))
    row.upi_id = payload.upi_id or None
    row.upi_payee_name = payload.upi_payee_name or None
    if payload.bank is not None:
        bank = payload.bank.model_dump()
        row.bank_details_encrypted = (
            encrypt_secret(json.dumps(bank)) if any(bank.values()) else None
        )
    row.instructions = payload.instructions or None

    connection = _connection(db, event.id)
    if payload.razorpay is not None:
        data = payload.razorpay
        if not data.key_id.startswith(f"rzp_{data.mode}_"):
            raise AppError("invalid_key", f"A {data.mode} key ID starts with rzp_{data.mode}_", 400)
        stored = _secrets(connection) if connection else {}
        if connection and connection.key_id != data.key_id and not data.key_secret:
            raise AppError("key_secret_required", "Enter the secret for the new key ID", 400)
        stored["key_secret"] = data.key_secret or stored.get("key_secret")
        stored["webhook_secret"] = data.webhook_secret or stored.get("webhook_secret")
        if not stored["key_secret"]:
            raise AppError("key_secret_required", "A key secret is required", 400)
        if connection is None:
            connection = PaymentGatewayConnection(**_tenant(event), provider=PROVIDER)
            db.add(connection)
        connection.mode = data.mode
        connection.key_id = data.key_id
        connection.is_active = data.is_active
        connection.credentials_encrypted = encrypt_secret(json.dumps(stored))
    db.flush()

    if "razorpay" in row.enabled_methods and not (connection and connection.is_active):
        raise AppError("gateway_missing", "Add active Razorpay keys before enabling it", 400)
    if "upi" in row.enabled_methods and not row.upi_id:
        raise AppError("upi_missing", "Add a UPI ID before enabling UPI", 400)
    if "bank_transfer" in row.enabled_methods and not (_bank(row) or {}).get("account_number"):
        raise AppError("bank_missing", "Add a bank account before enabling bank transfer", 400)
    _audit(db, event, actor, "payment.settings.update", row.id, methods=row.enabled_methods)
    db.flush()
    return serialize_settings(db, event)


def checkout_options(db: Session, event: Event, registration: Registration) -> dict:
    row = _settings_row(db, event)
    if row is None:
        return {"methods": [], "instructions": None, "upi": None, "bank": None}
    connection = _connection(db, event.id)
    methods = [
        method
        for method in row.enabled_methods
        if method != "razorpay" or (connection and connection.is_active)
    ]
    upi = None
    if "upi" in methods:
        query = urlencode(
            {
                "pa": row.upi_id,
                "pn": row.upi_payee_name or event.title,
                "am": str(registration.total_amount),
                "cu": registration.currency,
                "tn": registration.registration_code,
            }
        )
        uri = f"upi://pay?{query}"
        upi = {"upi_id": row.upi_id, "uri": uri, "qr": render.qr_data_url(uri)}
    return {
        "methods": methods,
        "instructions": row.instructions,
        "upi": upi,
        "bank": _bank(row) if "bank_transfer" in methods else None,
    }


# Payments


def _payments_for(db: Session, registration_id: uuid.UUID) -> list[Payment]:
    return list(
        db.scalars(
            select(Payment)
            .where(Payment.registration_id == registration_id)
            .order_by(Payment.created_at)
        )
    )


def refunded_total(db: Session, payment_id: uuid.UUID, statuses=("processed", "pending")) -> Decimal:
    return db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.payment_id == payment_id, Refund.status.in_(statuses)
        )
    )


def serialize_payment(db: Session, payment: Payment) -> dict:
    registration = db.get(Registration, payment.registration_id)
    profile = db.scalar(
        select(AttendeeProfile).where(
            AttendeeProfile.attendee_id == registration.primary_attendee_id
        )
    )
    receipts = db.scalars(
        select(PaymentReceipt).where(PaymentReceipt.payment_id == payment.id)
    ).all()
    refunds = db.scalars(
        select(Refund).where(Refund.payment_id == payment.id).order_by(Refund.created_at)
    ).all()
    return {
        "id": payment.id,
        "registration_id": payment.registration_id,
        "registration_code": registration.registration_code,
        "registration_status": registration.status,
        "payer_name": profile.full_name if profile else "",
        "amount": payment.amount,
        "currency": payment.currency,
        "method": payment.method,
        "status": payment.status,
        "verification_status": payment.verification_status,
        "provider_order_id": payment.provider_order_id,
        "provider_payment_id": payment.provider_payment_id,
        "external_reference": payment.external_reference,
        "note": payment.note,
        "rejection_reason": payment.rejection_reason,
        "paid_at": payment.paid_at,
        "reconciled_at": payment.reconciled_at,
        "created_at": payment.created_at,
        "refunded_amount": refunded_total(db, payment.id),
        "receipts": [{"id": item.id, "file_name": item.file_name} for item in receipts],
        "refunds": [
            {"id": item.id, "amount": item.amount, "status": item.status, "reason": item.reason}
            for item in refunds
        ],
    }


def get_payment(db: Session, event: Event, payment_id: uuid.UUID, *, lock: bool = False) -> Payment:
    stmt = select(Payment).where(Payment.id == payment_id, Payment.event_id == event.id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    payment = db.scalar(stmt)
    if payment is None:
        raise NotFoundError("Payment not found")
    return payment


def _lock_registration(db: Session, event: Event, registration_id: uuid.UUID) -> Registration:
    registration = db.scalar(
        select(Registration)
        .where(Registration.id == registration_id, Registration.event_id == event.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if registration is None:
        raise NotFoundError("Registration not found")
    return registration


def _require_payable(db: Session, registration: Registration) -> None:
    if registration.status != "pending_payment" or registration.total_amount <= 0:
        raise AppError("not_payable", "This registration does not need a payment", 409)
    package = lifecycle.locked_package(db, registration)
    if not lifecycle.has_capacity(package, lifecycle.party_size(db, registration)):
        raise AppError("sold_out", "This package is sold out", 409)


def _new_payment(event: Event, registration: Registration, method: str, **values) -> Payment:
    return Payment(
        **_tenant(event),
        registration_id=registration.id,
        amount=registration.total_amount,
        currency=registration.currency,
        method=method,
        **values,
    )


def settle(
    db: Session,
    event: Event,
    payment_id: uuid.UUID,
    actor: User | None,
    *,
    provider_payment_id: str | None = None,
) -> Payment:
    """Mark money as received and move the registration forward exactly once."""
    payment = get_payment(db, event, payment_id, lock=True)
    if payment.status in SETTLED:
        return payment
    registration = _lock_registration(db, event, payment.registration_id)
    payment.status = "paid"
    payment.verification_status = "verified"
    payment.paid_at = utcnow()
    payment.verified_by = actor.id if actor else None
    payment.rejection_reason = None
    if provider_payment_id:
        payment.provider_payment_id = provider_payment_id
    registration.payment_status = "paid"
    _audit(db, event, actor, "payment.paid", payment.id, method=payment.method)
    if registration.status == "pending_payment":
        settings = get_event_settings(db, event)
        if settings.approval_required and registration.created_by_user_id is None:
            lifecycle.set_status(db, event, registration, "pending_approval", actor)
        else:
            try:
                lifecycle.confirm(db, event, registration, actor)
            except AppError as exc:
                if exc.code != "sold_out":
                    raise
                # The money is already taken, so hold the seat request for finance to resolve.
                lifecycle.set_status(
                    db, event, registration, "waitlisted", actor, "Paid after the package sold out"
                )
    db.flush()
    return payment


def checkout(db: Session, event: Event, registration: Registration, payload: CheckoutRequest) -> dict:
    registration = _lock_registration(db, event, registration.id)
    _require_payable(db, registration)
    if payload.method not in checkout_options(db, event, registration)["methods"]:
        raise AppError("method_unavailable", "That payment method is not available", 400)
    existing = _payments_for(db, registration.id)
    if any(p.status == "pending" for p in existing):
        raise AppError("awaiting_verification", "A payment is already awaiting verification", 409)

    if payload.method == "razorpay":
        connection = _connection(db, event.id)
        payment = next(
            (
                p
                for p in existing
                if p.status == "initiated"
                and p.method == "razorpay"
                and p.amount == registration.total_amount
            ),
            None,
        )
        if payment is None:
            order = razorpay.create_order(
                connection.key_id,
                _secrets(connection)["key_secret"],
                amount_minor=minor_units(registration.total_amount),
                currency=registration.currency,
                receipt=registration.registration_code,
            )
            payment = _new_payment(
                event,
                registration,
                "razorpay",
                status="initiated",
                provider=PROVIDER,
                provider_order_id=order["id"],
            )
            db.add(payment)
            db.flush()
        return {
            "payment": serialize_payment(db, payment),
            "razorpay": {
                "key_id": connection.key_id,
                "order_id": payment.provider_order_id,
                "amount": minor_units(payment.amount),
                "currency": payment.currency,
                "name": event.title,
            },
        }

    if payload.method in {"upi", "bank_transfer"} and not (payload.reference or "").strip():
        raise AppError("reference_required", "Enter the transaction reference", 400)
    payment = _new_payment(
        event,
        registration,
        payload.method,
        status="pending",
        verification_status="submitted",
        external_reference=(payload.reference or "").strip() or None,
        note=payload.note,
    )
    db.add(payment)
    registration.payment_status = "pending"
    db.flush()
    _audit(db, event, None, "payment.submitted", payment.id, method=payment.method)
    return {"payment": serialize_payment(db, payment), "razorpay": None}


def add_receipt(
    db: Session, event: Event, payment: Payment, file_name: str, content_type: str, data: bytes
) -> dict:
    if payment.status != "pending":
        raise AppError("receipt_closed", "Receipts can be added only while awaiting review", 409)
    magic = RECEIPT_TYPES.get(content_type)
    if magic is None or not data.startswith(magic):
        raise AppError("invalid_receipt", "Upload a PNG, JPEG, or PDF receipt", 400)
    if len(data) > MAX_RECEIPT_BYTES:
        raise AppError("receipt_too_large", "Receipts must be 2 MB or smaller", 400)
    count = db.scalar(
        select(func.count()).select_from(PaymentReceipt).where(PaymentReceipt.payment_id == payment.id)
    )
    if count >= 3:
        raise AppError("receipt_limit", "A payment can have up to 3 receipts", 400)
    db.add(
        PaymentReceipt(
            **_tenant(event),
            payment_id=payment.id,
            file_name=file_name[:240],
            content_type=content_type,
            data=data,
        )
    )
    db.flush()
    return serialize_payment(db, payment)


def verify_razorpay(
    db: Session, event: Event, registration: Registration, payload: RazorpayVerify
) -> dict:
    payment = db.scalar(
        select(Payment).where(
            Payment.registration_id == registration.id,
            Payment.provider == PROVIDER,
            Payment.provider_order_id == payload.razorpay_order_id,
        )
    )
    connection = _connection(db, event.id)
    if payment is None or connection is None:
        raise NotFoundError("Payment not found")
    secret = _secrets(connection)["key_secret"]
    if not razorpay.verify_checkout_signature(
        secret, payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature
    ):
        raise AppError("invalid_signature", "Payment verification failed", 400)
    # The signature proves origin; the gateway lookup proves the money was captured.
    remote = razorpay.fetch_payment(connection.key_id, secret, payload.razorpay_payment_id)
    _apply_remote(db, event, payment, remote)
    return serialize_payment(db, get_payment(db, event, payment.id))


def _apply_remote(db: Session, event: Event, payment: Payment, remote: dict) -> None:
    if remote.get("order_id") != payment.provider_order_id:
        raise AppError("payment_mismatch", "Gateway payment belongs to another order", 409)
    if (
        remote.get("amount") != minor_units(payment.amount)
        or remote.get("currency") != payment.currency
    ):
        raise AppError("amount_mismatch", "Gateway amount does not match this payment", 409)
    status = remote.get("status")
    if status == "captured":
        settle(db, event, payment.id, None, provider_payment_id=remote["id"])
    elif status == "authorized" and payment.status in OPEN:
        payment.status = "authorized"
    elif status == "failed" and payment.status in OPEN:
        # A failed attempt leaves the order open for another try.
        payment.status = "initiated"
        payment.note = "Last gateway attempt failed"
    db.flush()


def record_payment(db: Session, event: Event, payload: RecordPayment, actor: User) -> dict:
    registration = _lock_registration(db, event, payload.registration_id)
    _require_payable(db, registration)
    for other in _payments_for(db, registration.id):
        if other.status in OPEN:
            other.status = "cancelled"
    payment = _new_payment(
        event,
        registration,
        payload.method,
        status="pending",
        external_reference=payload.reference,
        note=payload.note,
    )
    db.add(payment)
    db.flush()
    _audit(db, event, actor, "payment.record", payment.id, method=payment.method)
    settle(db, event, payment.id, actor)
    return serialize_payment(db, payment)


def verify_manual(db: Session, event: Event, payment_id: uuid.UUID, actor: User) -> dict:
    payment = get_payment(db, event, payment_id, lock=True)
    if payment.status != "pending" or payment.provider:
        raise AppError("not_verifiable", "Only submitted offline payments can be verified", 409)
    settle(db, event, payment.id, actor)
    return serialize_payment(db, payment)


def reject_payment(
    db: Session, event: Event, payment_id: uuid.UUID, reason: str, actor: User
) -> dict:
    payment = get_payment(db, event, payment_id, lock=True)
    if payment.status != "pending" or payment.provider:
        raise AppError("not_verifiable", "Only submitted offline payments can be rejected", 409)
    registration = _lock_registration(db, event, payment.registration_id)
    payment.status = "failed"
    payment.verification_status = "rejected"
    payment.rejection_reason = reason
    if registration.payment_status != "paid":
        registration.payment_status = "failed"
    _audit(db, event, actor, "payment.reject", payment.id)
    db.flush()
    return serialize_payment(db, payment)


def refresh_refund_state(db: Session, event: Event, payment: Payment) -> None:
    processed = refunded_total(db, payment.id, ("processed",))
    if refunded_total(db, payment.id, ("pending",)) > 0:
        payment.status = "refund_pending"
    elif processed >= payment.amount:
        payment.status = "refunded"
    elif processed > 0:
        payment.status = "partially_refunded"
    else:
        payment.status = "paid"
    registration = _lock_registration(db, event, payment.registration_id)
    others = [p for p in _payments_for(db, registration.id) if p.id != payment.id]
    registration.payment_status = (
        "paid" if any(p.status == "paid" for p in others) else payment.status
    )
    db.flush()


def refund(
    db: Session, event: Event, payment_id: uuid.UUID, payload: RefundRequest, actor: User
) -> dict:
    payment = get_payment(db, event, payment_id, lock=True)
    if payment.status not in SETTLED:
        raise AppError("not_refundable", "Only received payments can be refunded", 409)
    available = payment.amount - refunded_total(db, payment.id)
    if payload.amount > available:
        raise AppError("refund_too_large", f"At most {available} can be refunded", 400)
    status, provider_refund_id = "processed", None
    if payment.provider == PROVIDER:
        connection = _connection(db, event.id)
        remote = razorpay.create_refund(
            connection.key_id,
            _secrets(connection)["key_secret"],
            payment.provider_payment_id,
            amount_minor=minor_units(payload.amount),
        )
        provider_refund_id = remote["id"]
        status = "processed" if remote.get("status") == "processed" else "pending"
    db.add(
        Refund(
            **_tenant(event),
            payment_id=payment.id,
            amount=payload.amount,
            status=status,
            reason=payload.reason,
            provider_refund_id=provider_refund_id,
            created_by=actor.id,
        )
    )
    db.flush()
    refresh_refund_state(db, event, payment)
    if payload.cancel_registration:
        registration = _lock_registration(db, event, payment.registration_id)
        lifecycle.cancel(db, event, registration, actor, f"Refund: {payload.reason}")
    _audit(db, event, actor, "payment.refund", payment.id, amount=str(payload.amount))
    db.flush()
    return serialize_payment(db, payment)


# Reconciliation


def reconcile(db: Session, event: Event, payment_id: uuid.UUID, actor: User) -> dict:
    payment = get_payment(db, event, payment_id, lock=True)
    if payment.provider == PROVIDER and payment.status in OPEN:
        connection = _connection(db, event.id)
        attempts = razorpay.fetch_order_payments(
            connection.key_id, _secrets(connection)["key_secret"], payment.provider_order_id
        )
        for wanted in ("captured", "authorized"):
            match = next((item for item in attempts if item.get("status") == wanted), None)
            if match:
                _apply_remote(db, event, payment, match)
                break
    if payment.status in SETTLED:
        payment.reconciled_at = utcnow()
        payment.reconciled_by = actor.id
        _audit(db, event, actor, "payment.reconcile", payment.id)
    elif not payment.provider:
        raise AppError("not_reconcilable", "Verify the payment before reconciling it", 409)
    db.flush()
    return serialize_payment(db, payment)


def overview(db: Session, event: Event) -> dict:
    payments = list(
        db.scalars(
            select(Payment).where(Payment.event_id == event.id).order_by(Payment.created_at.desc())
        )
    )
    rows = [serialize_payment(db, item) for item in payments]
    totals: dict[str, dict] = {}
    received: dict[uuid.UUID, int] = {}
    issues: list[dict] = []
    for row in rows:
        if row["status"] not in SETTLED:
            continue
        bucket = totals.setdefault(
            row["currency"], {"currency": row["currency"], "collected": 0, "refunded": 0}
        )
        bucket["collected"] += row["amount"]
        processed = sum(r["amount"] for r in row["refunds"] if r["status"] == "processed")
        bucket["refunded"] += processed
        if row["status"] != "refunded":
            received[row["registration_id"]] = received.get(row["registration_id"], 0) + 1
            if row["registration_status"] in {"cancelled", "waitlisted"}:
                issues.append(
                    {
                        "payment_id": row["id"],
                        "message": f"{row['registration_code']} is {row['registration_status']} "
                        "but still holds money",
                    }
                )
    for row in rows:
        if received.get(row["registration_id"], 0) > 1:
            received.pop(row["registration_id"])
            issues.append(
                {
                    "payment_id": row["id"],
                    "message": f"{row['registration_code']} was paid more than once",
                }
            )
    for bucket in totals.values():
        bucket["net"] = bucket["collected"] - bucket["refunded"]
    return {
        "payments": rows,
        "totals": list(totals.values()),
        "awaiting_verification": sum(r["verification_status"] == "submitted" and r["status"] == "pending" for r in rows),
        "unreconciled": sum(r["status"] in SETTLED and r["reconciled_at"] is None for r in rows),
        "issues": issues,
    }


def revenue_totals(db: Session, event_ids: list[uuid.UUID]) -> list[dict]:
    """Net money received, per currency."""
    if not event_ids:
        return []
    totals: dict[str, Decimal] = {}
    for currency, amount in db.execute(
        select(Payment.currency, func.sum(Payment.amount))
        .where(Payment.event_id.in_(event_ids), Payment.status.in_(SETTLED))
        .group_by(Payment.currency)
    ):
        totals[currency] = amount
    for currency, amount in db.execute(
        select(Payment.currency, func.sum(Refund.amount))
        .join(Payment, Payment.id == Refund.payment_id)
        .where(Refund.event_id.in_(event_ids), Refund.status == "processed")
        .group_by(Payment.currency)
    ):
        totals[currency] = totals.get(currency, Decimal(0)) - amount
    return [{"currency": currency, "amount": amount} for currency, amount in totals.items()]


# Webhooks


def handle_razorpay_webhook(db: Session, body: bytes, signature: str, event_header: str | None) -> dict:
    try:
        data = json.loads(body)
        entities = data.get("payload", {})
        payment_entity = entities.get("payment", {}).get("entity", {})
        refund_entity = entities.get("refund", {}).get("entity", {})
        order_id = payment_entity.get("order_id") or entities.get("order", {}).get("entity", {}).get("id")
        kind = str(data.get("event", ""))
    except (ValueError, AttributeError) as exc:
        raise AppError("invalid_payload", "Invalid webhook payload", 400) from exc

    # The payload only selects which secret to check; nothing changes before verification.
    payment = None
    if order_id:
        payment = db.scalar(
            select(Payment).where(Payment.provider == PROVIDER, Payment.provider_order_id == order_id)
        )
    elif refund_entity.get("payment_id"):
        payment = db.scalar(
            select(Payment).where(
                Payment.provider == PROVIDER,
                Payment.provider_payment_id == refund_entity["payment_id"],
            )
        )
    connection = _connection(db, payment.event_id) if payment else None
    secret = _secrets(connection).get("webhook_secret") if connection else None
    if not secret or not razorpay.verify_webhook_signature(secret, body, signature):
        raise AppError("invalid_signature", "Webhook signature verification failed", 400)

    event = db.get(Event, payment.event_id)
    digest = hashlib.sha256(body).hexdigest()
    record = WebhookEvent(
        **_tenant(event),
        provider=PROVIDER,
        provider_event_id=(event_header or digest)[:160],
        payload_hash=digest,
    )
    try:
        with db.begin_nested():
            db.add(record)
    except IntegrityError:
        return {"status": "duplicate"}

    if kind in {"payment.captured", "order.paid", "payment.authorized", "payment.failed"}:
        if payment_entity:
            _apply_remote(db, event, payment, payment_entity)
    elif kind in {"refund.processed", "refund.failed"}:
        item = db.scalar(
            select(Refund).where(
                Refund.payment_id == payment.id,
                Refund.provider_refund_id == refund_entity.get("id"),
            )
        )
        if item:
            item.status = "processed" if kind == "refund.processed" else "failed"
            db.flush()
            refresh_refund_state(db, event, get_payment(db, event, payment.id, lock=True))
    record.processed_at = utcnow()
    db.flush()
    return {"status": "processed"}
