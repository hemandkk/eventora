import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_client_ip, get_current_auth, require_csrf
from app.core.exceptions import AppError, NotFoundError
from app.core.redis import get_redis
from app.core.security import derive_token
from app.models import Event, PaymentReceipt, Registration, RegistrationPackage, Ticket
from app.modules.payments import service
from app.modules.payments.schemas import (
    CheckoutRequest,
    PaymentSettingsWrite,
    RazorpayVerify,
    RecordPayment,
    RefundRequest,
    RejectPayment,
)
from app.modules.rbac.service import require_event_permission
from app.modules.tickets import service as tickets

router = APIRouter(tags=["payments"])
csrf = [Depends(require_csrf)]


def _event(auth: AuthContext, event_id: UUID, permission: str) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, permission)


@router.get("/events/{event_id}/payment-settings")
def get_payment_settings(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    return service.serialize_settings(auth.db, _event(auth, event_id, "payment.configure"))


@router.put("/events/{event_id}/payment-settings", dependencies=csrf)
def put_payment_settings(
    event_id: UUID, payload: PaymentSettingsWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "payment.configure")
    return service.save_settings(auth.db, event, payload, auth.user)


@router.get("/events/{event_id}/payments")
def list_payments(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    return service.overview(auth.db, _event(auth, event_id, "payment.view"))


@router.post("/events/{event_id}/payments", dependencies=csrf)
def record_payment(
    event_id: UUID, payload: RecordPayment, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "payment.verify")
    return service.record_payment(auth.db, event, payload, auth.user)


@router.post("/events/{event_id}/payments/{payment_id}/verify", dependencies=csrf)
def verify_payment(
    event_id: UUID, payment_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "payment.verify")
    return service.verify_manual(auth.db, event, payment_id, auth.user)


@router.post("/events/{event_id}/payments/{payment_id}/reject", dependencies=csrf)
def reject_payment(
    event_id: UUID,
    payment_id: UUID,
    payload: RejectPayment,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "payment.verify")
    return service.reject_payment(auth.db, event, payment_id, payload.reason, auth.user)


@router.post("/events/{event_id}/payments/{payment_id}/refunds", dependencies=csrf)
def refund_payment(
    event_id: UUID,
    payment_id: UUID,
    payload: RefundRequest,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "payment.refund")
    return service.refund(auth.db, event, payment_id, payload, auth.user)


@router.post("/events/{event_id}/payments/{payment_id}/reconcile", dependencies=csrf)
def reconcile_payment(
    event_id: UUID, payment_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "payment.verify")
    return service.reconcile(auth.db, event, payment_id, auth.user)


@router.get("/events/{event_id}/payments/{payment_id}/receipts/{receipt_id}")
def download_receipt(
    event_id: UUID,
    payment_id: UUID,
    receipt_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
) -> Response:
    event = _event(auth, event_id, "payment.view")
    payment = service.get_payment(auth.db, event, payment_id)
    receipt = auth.db.get(PaymentReceipt, receipt_id)
    if receipt is None or receipt.payment_id != payment.id:
        raise NotFoundError("Receipt not found")
    extension = {"image/png": "png", "image/jpeg": "jpg"}.get(receipt.content_type, "pdf")
    return _file(receipt.data, receipt.content_type, f"receipt-{payment.id}.{extension}")


def _file(data: bytes, media_type: str, name: str) -> Response:
    return Response(
        data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# Public: the registrant proves ownership with the token from their registration.


def _rate_limit(request: Request) -> None:
    key = f"rate:public-registration:{get_client_ip(request) or 'unknown'}"
    redis = get_redis()
    count = redis.incr(key)
    if count == 1:
        redis.expire(key, 60)
    if count > 60:
        raise AppError("rate_limited", "Too many requests. Try again shortly.", 429)


def _owned(
    registration_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    token: str = Header(default="", alias="X-Registration-Token"),
) -> tuple[Session, Event, Registration]:
    _rate_limit(request)
    expected = derive_token("registration", registration_id)
    registration = db.get(Registration, registration_id)
    if registration is None or not hmac.compare_digest(expected.encode(), token.encode()):
        raise NotFoundError("Registration not found")
    event = db.get(Event, registration.event_id)
    if event.deleted_at is not None:
        raise NotFoundError("Registration not found")
    return db, event, registration


def _summary(db: Session, event: Event, registration: Registration) -> dict:
    payments = [
        service.serialize_payment(db, item)
        for item in service._payments_for(db, registration.id)
    ]
    public_keys = ("id", "amount", "currency", "method", "status", "rejection_reason", "receipts")
    package = db.get(RegistrationPackage, registration.package_id)
    return {
        "id": registration.id,
        "registration_code": registration.registration_code,
        "status": registration.status,
        "payment_status": registration.payment_status,
        "total_amount": registration.total_amount,
        "currency": registration.currency,
        "package_name": package.name,
        "event": {"title": event.title, "slug": event.slug},
        "checkout": service.checkout_options(db, event, registration)
        if registration.status == "pending_payment"
        else None,
        "payments": [{key: item[key] for key in public_keys} for item in payments],
        "tickets": [
            {key: item[key] for key in ("id", "ticket_code", "attendee_name", "status")}
            for item in tickets.list_tickets(db, event, registration.id)
            if item["status"] == "active"
        ],
    }


@router.get("/public/registrations/{registration_id}")
def public_registration(owned=Depends(_owned)) -> dict:
    return _summary(*owned)


@router.post("/public/registrations/{registration_id}/payments")
def public_checkout(payload: CheckoutRequest, owned=Depends(_owned)) -> dict:
    db, event, registration = owned
    result = service.checkout(db, event, registration, payload)
    return {"razorpay": result["razorpay"], "payment_id": result["payment"]["id"]}


@router.post("/public/registrations/{registration_id}/payments/razorpay/verify")
def public_verify(payload: RazorpayVerify, owned=Depends(_owned)) -> dict:
    db, event, registration = owned
    service.verify_razorpay(db, event, registration, payload)
    db.refresh(registration)
    return _summary(db, event, registration)


@router.post("/public/registrations/{registration_id}/payments/{payment_id}/receipt")
async def public_receipt(
    payment_id: UUID, file: UploadFile = File(...), owned=Depends(_owned)
) -> dict:
    db, event, registration = owned
    payment = service.get_payment(db, event, payment_id)
    if payment.registration_id != registration.id:
        raise NotFoundError("Payment not found")
    data = await file.read(service.MAX_RECEIPT_BYTES + 1)
    service.add_receipt(
        db, event, payment, file.filename or "receipt", file.content_type or "", data
    )
    return {"status": "received"}


@router.get("/public/registrations/{registration_id}/confirmation.pdf")
def public_confirmation(owned=Depends(_owned)) -> Response:
    db, event, registration = owned
    data = tickets.confirmation_pdf(db, event, registration)
    return _file(data, "application/pdf", f"{registration.registration_code}.pdf")


@router.get("/public/registrations/{registration_id}/tickets/{ticket_id}")
def public_ticket(ticket_id: UUID, format: str = "pdf", owned=Depends(_owned)) -> Response:
    db, event, registration = owned
    ticket = db.scalar(
        select(Ticket).where(Ticket.id == ticket_id, Ticket.registration_id == registration.id)
    )
    if ticket is None:
        raise NotFoundError("Ticket not found")
    fmt = "png" if format == "png" else "pdf"
    data = tickets.ticket_file(db, event, ticket, fmt)
    media = "image/png" if fmt == "png" else "application/pdf"
    return _file(data, media, f"{ticket.ticket_code}.{fmt}")


@router.post("/webhooks/payments/razorpay")
async def razorpay_webhook(
    request: Request,
    db: Session = Depends(get_db),
    signature: str = Header(default="", alias="X-Razorpay-Signature"),
    event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
) -> dict:
    body = await request.body()
    if len(body) > 256_000:
        raise AppError("payload_too_large", "Payload too large", 413)
    return service.handle_razorpay_webhook(db, body, signature, event_id)
