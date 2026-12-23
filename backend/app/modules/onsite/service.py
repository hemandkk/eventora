import io
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import hash_token, utcnow
from app.models import (
    AccessScan,
    Attendee,
    AttendeeCredential,
    AttendeePhoto,
    AttendeeProfile,
    BadgeTemplate,
    CheckIn,
    Event,
    PackageEntitlement,
    Payment,
    PrintedBadge,
    Registration,
    RegistrationPackage,
    RegistrationParticipant,
    Ticket,
    User,
)
from app.modules.audit.service import write_audit
from app.modules.onsite.schemas import CounterPayment, SpotRequest
from app.modules.payments import service as payments
from app.modules.payments.schemas import RecordPayment
from app.modules.registrations import service as registrations
from app.modules.registrations.schemas import RegistrationCreate
from app.modules.tickets import render
from app.modules.tickets import service as tickets
from app.modules.tickets.schemas import TicketLayout

DEFAULT_BADGE_LAYOUT = {
    "width": 600,
    "height": 450,
    "background": "#ffffff",
    "elements": [
        {"type": "shape", "x": 0, "y": 0, "w": 600, "h": 72, "color": "#0f766e"},
        {"type": "text", "x": 24, "y": 20, "w": 552, "h": 40, "content": "{{event_name}}",
         "font_size": 26, "color": "#ffffff", "align": "center"},
        {"type": "text", "x": 24, "y": 104, "w": 552, "h": 116, "content": "{{attendee_name}}",
         "font_size": 40, "color": "#111827", "align": "center"},
        {"type": "text", "x": 24, "y": 224, "w": 552, "h": 32, "content": "{{company}}",
         "font_size": 22, "color": "#4b5563", "align": "center"},
        {"type": "text", "x": 24, "y": 384, "w": 340, "h": 32, "content": "{{package}}",
         "font_size": 24, "color": "#0f766e"},
        {"type": "qr", "x": 420, "y": 268, "w": 160, "h": 160},
    ],
}
MAX_PHOTO_BYTES = 4 * 1024 * 1024


def _tenant(event: Event) -> dict:
    return {"organization_id": event.organization_id, "event_id": event.id}


def _audit(db: Session, event: Event, actor: User, action: str, kind: str, resource_id, **metadata):
    write_audit(
        db,
        action=action,
        resource_type=kind,
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(resource_id),
        metadata=metadata or None,
    )


def _profile(db: Session, attendee_id: uuid.UUID) -> AttendeeProfile | None:
    return db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == attendee_id))


def _active_check_in(db: Session, participant_id: uuid.UUID) -> CheckIn | None:
    return db.scalar(
        select(CheckIn).where(
            CheckIn.participant_id == participant_id, CheckIn.undone_at.is_(None)
        )
    )


def _has_photo(db: Session, attendee_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(AttendeePhoto.id).where(AttendeePhoto.attendee_id == attendee_id))
    )


# Lookup


def _mask_email(value: str | None) -> str | None:
    if not value or "@" not in value:
        return None
    name, domain = value.split("@", 1)
    return f"{name[:2]}***@{domain}"


def serialize_counter(db: Session, event: Event, registration: Registration) -> dict:
    """What counter staff need to serve one registration, with contact details masked."""
    package = db.get(RegistrationPackage, registration.package_id)
    people = []
    rows = db.scalars(
        select(RegistrationParticipant)
        .where(RegistrationParticipant.registration_id == registration.id)
        .order_by(RegistrationParticipant.role.desc(), RegistrationParticipant.created_at)
    )
    for participant in rows:
        attendee = db.get(Attendee, participant.attendee_id)
        profile = _profile(db, attendee.id)
        ticket = db.scalar(
            select(Ticket).where(
                Ticket.participant_id == participant.id, Ticket.status == "active"
            )
        )
        check_in = _active_check_in(db, participant.id)
        phone = profile.phone if profile else None
        people.append(
            {
                "participant_id": participant.id,
                "attendee_id": attendee.id,
                "attendee_code": attendee.attendee_code,
                "name": profile.full_name if profile else "",
                "company": profile.company if profile else None,
                "email": _mask_email(profile.email if profile else None),
                "phone": f"***{phone[-4:]}" if phone else None,
                "role": participant.role,
                "has_photo": _has_photo(db, attendee.id),
                "ticket_id": ticket.id if ticket else None,
                "ticket_code": ticket.ticket_code if ticket else None,
                "checked_in_at": check_in.checked_in_at if check_in else None,
                "check_in_id": check_in.id if check_in else None,
                "badges_printed": db.scalar(
                    select(func.count())
                    .select_from(PrintedBadge)
                    .where(PrintedBadge.attendee_id == attendee.id)
                ),
            }
        )
    awaiting = db.scalar(
        select(Payment.id).where(
            Payment.registration_id == registration.id, Payment.status == "pending"
        )
    )
    return {
        "id": registration.id,
        "registration_code": registration.registration_code,
        "status": registration.status,
        "payment_status": registration.payment_status,
        "total_amount": registration.total_amount,
        "currency": registration.currency,
        "package_name": package.name if package else None,
        "awaiting_verification": bool(awaiting),
        "participants": people,
    }


def lookup(db: Session, event: Event, query: str) -> list[dict]:
    term = query.strip()
    if len(term) < 2:
        return []
    like = "%" + term.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
    matches = (
        select(RegistrationParticipant.registration_id)
        .join(Attendee, Attendee.id == RegistrationParticipant.attendee_id)
        .join(AttendeeProfile, AttendeeProfile.attendee_id == Attendee.id)
        .outerjoin(Ticket, Ticket.participant_id == RegistrationParticipant.id)
        .where(
            RegistrationParticipant.event_id == event.id,
            or_(
                AttendeeProfile.full_name.ilike(like, escape="\\"),
                AttendeeProfile.email.ilike(like, escape="\\"),
                AttendeeProfile.phone.ilike(like, escape="\\"),
                Attendee.attendee_code.ilike(like, escape="\\"),
                Ticket.ticket_code.ilike(like, escape="\\"),
            ),
        )
    )
    rows = db.scalars(
        select(Registration)
        .where(
            Registration.event_id == event.id,
            or_(
                Registration.id.in_(matches),
                Registration.registration_code.ilike(like, escape="\\"),
            ),
        )
        .order_by(Registration.created_at.desc())
        .limit(15)
    )
    return [serialize_counter(db, event, row) for row in rows]


def get_registration(db: Session, event: Event, registration_id: uuid.UUID) -> Registration:
    registration = db.get(Registration, registration_id)
    if registration is None or registration.event_id != event.id:
        raise NotFoundError("Registration not found")
    return registration


# Walk-in registration and payment


def options(db: Session, event: Event) -> dict:
    return {
        "packages": [
            item for item in registrations.list_packages(db, event) if item["status"] == "active"
        ],
        "form": registrations.get_form(db, event),
    }


def collect_payment(
    db: Session,
    event: Event,
    registration_id: uuid.UUID,
    payload: CounterPayment,
    actor: User,
) -> dict:
    registration = get_registration(db, event, registration_id)
    # Lock first so a submission cannot arrive between the check and the payment.
    db.execute(select(Registration.id).where(Registration.id == registration.id).with_for_update())
    if db.scalar(
        select(Payment.id).where(
            Payment.registration_id == registration.id, Payment.status == "pending"
        )
    ):
        raise AppError(
            "awaiting_verification",
            "A submitted payment is awaiting review. Ask finance to verify or reject it first.",
            409,
        )
    payments.record_payment(
        db,
        event,
        RecordPayment(
            registration_id=registration.id,
            method=payload.method,
            reference=payload.reference,
            note="Collected at the venue",
        ),
        actor,
    )
    db.refresh(registration)
    return serialize_counter(db, event, registration)


def spot_register(
    db: Session, event: Event, payload: SpotRequest, actor: User, idempotency_key: str | None
) -> dict:
    created = registrations.create_registration(
        db,
        event,
        RegistrationCreate(
            package_id=payload.package_id,
            primary=payload.primary,
            companions=payload.companions,
            registration_type="spot",
            source="onsite",
        ),
        actor=actor,
        public=False,
        idempotency_key=f"spot:{idempotency_key}"[:120] if idempotency_key else None,
    )
    registration = db.get(Registration, created["id"])
    if payload.payment and registration.status == "pending_payment":
        return collect_payment(db, event, registration.id, payload.payment, actor)
    return serialize_counter(db, event, registration)


# Check-in


def card_token(event: Event, uid: str) -> str:
    """What is hashed for an RFID card, so one card can be reused across events."""
    return f"rfid:{event.id}:{uid}"


def resolve(db: Session, event: Event, code: str) -> tuple[Ticket | None, str, bool]:
    """Return the ticket, how it was identified, and whether that credential still works."""
    code = code.strip()
    uid = "".join(char for char in code.upper() if char.isalnum())
    credential = db.scalar(
        select(AttendeeCredential).where(
            AttendeeCredential.event_id == event.id,
            AttendeeCredential.token_hash.in_(
                [hash_token(code), hash_token(card_token(event, uid))]
            ),
        )
    )
    if credential:
        return (
            db.get(Ticket, credential.ticket_id),
            credential.credential_type,
            credential.status == "active",
        )
    ticket = db.scalar(
        select(Ticket).where(Ticket.event_id == event.id, Ticket.ticket_code == code.upper())
    )
    return ticket, "manual", True


def _eligibility(db: Session, ticket: Ticket, usable: bool) -> tuple[str, str | None]:
    if ticket.status != "active" or not usable:
        return "revoked", "This ticket was revoked or replaced"
    registration = db.get(Registration, ticket.registration_id)
    if registration.status != "confirmed":
        return "not_eligible", f"Registration is {registration.status.replace('_', ' ')}"
    admits = db.scalar(
        select(PackageEntitlement.id).where(
            PackageEntitlement.package_id == ticket.package_id,
            PackageEntitlement.entitlement_type == "admission",
        )
    )
    if not admits:
        return "not_eligible", "This package does not include event admission"
    check_in = _active_check_in(db, ticket.participant_id)
    if check_in:
        return "already_used", f"Already checked in at {check_in.station}"
    return "granted", None


def serialize_scan(db: Session, scan: AccessScan) -> dict:
    ticket = db.get(Ticket, scan.ticket_id) if scan.ticket_id else None
    profile = _profile(db, scan.attendee_id) if scan.attendee_id else None
    package = db.get(RegistrationPackage, ticket.package_id) if ticket else None
    check_in = _active_check_in(db, ticket.participant_id) if ticket else None
    return {
        "id": scan.id,
        "result": scan.result,
        "denial_reason": scan.denial_reason,
        "method": scan.method,
        "station": scan.station,
        "scanned_at": scan.scanned_at,
        "attendee_id": scan.attendee_id,
        "attendee_name": profile.full_name if profile else None,
        "company": profile.company if profile else None,
        "package_name": package.name if package else None,
        "ticket_code": ticket.ticket_code if ticket else None,
        "registration_id": ticket.registration_id if ticket else None,
        "checked_in_at": check_in.checked_in_at if check_in else None,
        "has_photo": _has_photo(db, scan.attendee_id) if scan.attendee_id else False,
    }


def scan(
    db: Session,
    event: Event,
    code: str,
    station: str,
    key: str,
    *,
    staff_user_id: uuid.UUID,
    device_id: uuid.UUID | None = None,
) -> dict:
    """Main-entrance check-in."""
    ticket, method, usable = resolve(db, event, code)
    if ticket:
        # Serialise every scan of this person; concurrent counters wait here.
        db.execute(
            select(RegistrationParticipant.id)
            .where(RegistrationParticipant.id == ticket.participant_id)
            .with_for_update()
        )
        db.refresh(ticket)
    earlier = db.scalar(
        select(AccessScan).where(
            AccessScan.event_id == event.id, AccessScan.idempotency_key == key
        )
    )
    if earlier:
        # A retry after a lost response gets the original answer, never a second entry.
        same_ticket = earlier.ticket_id == (ticket.id if ticket else None)
        if not same_ticket or earlier.access_point_id is not None:
            raise ConflictError("This scan key was already used for another code")
        return serialize_scan(db, earlier)

    if ticket is None:
        result, reason = "invalid", "No ticket for this event matches the code"
    else:
        result, reason = _eligibility(db, ticket, usable)
    now = utcnow()
    record = AccessScan(
        **_tenant(event),
        attendee_id=ticket.attendee_id if ticket else None,
        ticket_id=ticket.id if ticket else None,
        staff_user_id=staff_user_id,
        device_id=device_id,
        station=station,
        method=method,
        result=result,
        denial_reason=reason,
        idempotency_key=key,
        scanned_at=now,
    )
    db.add(record)
    db.flush()
    if result == "granted":
        db.add(
            CheckIn(
                **_tenant(event),
                participant_id=ticket.participant_id,
                attendee_id=ticket.attendee_id,
                ticket_id=ticket.id,
                scan_id=record.id,
                station=station,
                checked_in_by=staff_user_id,
                checked_in_at=now,
            )
        )
        db.flush()
    return serialize_scan(db, record)


def undo_check_in(
    db: Session, event: Event, check_in_id: uuid.UUID, reason: str, actor: User
) -> dict:
    check_in = db.scalar(
        select(CheckIn)
        .where(CheckIn.id == check_in_id, CheckIn.event_id == event.id)
        .with_for_update()
    )
    if check_in is None:
        raise NotFoundError("Check-in not found")
    if check_in.undone_at is None:
        check_in.undone_at = utcnow()
        check_in.undone_by = actor.id
        check_in.undo_reason = reason
        _audit(db, event, actor, "checkin.undo", "check_in", check_in.id, reason=reason)
        db.flush()
    return {"id": check_in.id, "undone_at": check_in.undone_at}


# Dashboard


def dashboard(db: Session, event: Event, *, include_money: bool) -> dict:
    admitted = (
        select(Ticket.participant_id, Ticket.package_id)
        .join(Registration, Registration.id == Ticket.registration_id)
        .where(
            Ticket.event_id == event.id,
            Ticket.status == "active",
            Registration.status == "confirmed",
            Ticket.package_id.in_(
                select(PackageEntitlement.package_id).where(
                    PackageEntitlement.event_id == event.id,
                    PackageEntitlement.entitlement_type == "admission",
                )
            ),
        )
        .subquery()
    )
    joined = (
        select(admitted.c.package_id, func.count(), func.count(CheckIn.id))
        .select_from(admitted)
        .outerjoin(
            CheckIn,
            (CheckIn.participant_id == admitted.c.participant_id) & CheckIn.undone_at.is_(None),
        )
        .group_by(admitted.c.package_id)
    )
    packages = [
        {
            "name": db.get(RegistrationPackage, package_id).name,
            "expected": expected,
            "checked_in": arrived,
        }
        for package_id, expected, arrived in db.execute(joined)
    ]
    results = dict(
        db.execute(
            select(AccessScan.result, func.count())
            .where(AccessScan.event_id == event.id, AccessScan.access_point_id.is_(None))
            .group_by(AccessScan.result)
        ).all()
    )
    stations = [
        {"station": station, "checked_in": count}
        for station, count in db.execute(
            select(CheckIn.station, func.count())
            .where(CheckIn.event_id == event.id, CheckIn.undone_at.is_(None))
            .group_by(CheckIn.station)
            .order_by(CheckIn.station)
        )
    ]
    recent = db.scalars(
        select(AccessScan)
        .where(AccessScan.event_id == event.id, AccessScan.access_point_id.is_(None))
        .order_by(AccessScan.scanned_at.desc())
        .limit(15)
    )
    expected = sum(item["expected"] for item in packages)
    arrived = sum(item["checked_in"] for item in packages)
    collections = None
    if include_money:
        collections = [
            {
                "staff": name,
                "method": method,
                "currency": currency,
                "amount": amount,
                "count": count,
            }
            for name, method, currency, amount, count in db.execute(
                select(
                    User.full_name,
                    Payment.method,
                    Payment.currency,
                    func.sum(Payment.amount),
                    func.count(),
                )
                .join(User, User.id == Payment.verified_by)
                .where(
                    Payment.event_id == event.id,
                    Payment.note == "Collected at the venue",
                    Payment.status.in_(payments.SETTLED),
                )
                .group_by(User.full_name, Payment.method, Payment.currency)
                .order_by(User.full_name)
            )
        ]
    return {
        "expected": expected,
        "checked_in": arrived,
        "remaining": expected - arrived,
        "walk_ins": db.scalar(
            select(func.count())
            .select_from(RegistrationParticipant)
            .join(Registration, Registration.id == RegistrationParticipant.registration_id)
            .where(
                Registration.event_id == event.id,
                Registration.registration_type == "spot",
                Registration.status != "cancelled",
            )
        ),
        "denied": sum(
            count for result, count in results.items()
            if result not in {"granted", "not_verified"}
        ),
        "packages": packages,
        "stations": stations,
        "recent": [serialize_scan(db, item) for item in recent],
        "collections": collections,
    }


# Photos


def _attendee(db: Session, event: Event, attendee_id: uuid.UUID) -> Attendee:
    attendee = db.get(Attendee, attendee_id)
    if attendee is None or attendee.event_id != event.id:
        raise NotFoundError("Attendee not found")
    return attendee


def save_photo(
    db: Session, event: Event, attendee_id: uuid.UUID, data: bytes, actor: User
) -> None:
    attendee = _attendee(db, event, attendee_id)
    if len(data) > MAX_PHOTO_BYTES:
        raise AppError("photo_too_large", "Photos must be 4 MB or smaller", 400)
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in {"JPEG", "PNG"} or image.width * image.height > 25_000_000:
            raise AppError("invalid_photo", "Upload a JPEG or PNG photo", 400)
        # Re-encoding drops EXIF data such as GPS position.
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError("invalid_photo", "The photo could not be read", 400) from exc
    image.thumbnail((600, 600))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    photo = db.scalar(select(AttendeePhoto).where(AttendeePhoto.attendee_id == attendee.id))
    if photo is None:
        photo = AttendeePhoto(**_tenant(event), attendee_id=attendee.id)
        db.add(photo)
    photo.data = buffer.getvalue()
    db.flush()
    profile = _profile(db, attendee.id)
    if profile:
        profile.photo_key = f"db:{photo.id}"
    _audit(db, event, actor, "attendee.photo.save", "attendee", attendee.id)
    db.flush()


def get_photo(db: Session, event: Event, attendee_id: uuid.UUID) -> bytes:
    attendee = _attendee(db, event, attendee_id)
    photo = db.scalar(select(AttendeePhoto).where(AttendeePhoto.attendee_id == attendee.id))
    if photo is None:
        raise NotFoundError("No photo for this attendee")
    return photo.data


# Badges


def badge_template(db: Session, event: Event) -> dict:
    row = db.scalar(
        select(BadgeTemplate)
        .where(BadgeTemplate.event_id == event.id)
        .order_by(BadgeTemplate.version_number.desc())
    )
    if row is None:
        return {"layout": DEFAULT_BADGE_LAYOUT, "version_number": 0}
    return {"layout": row.layout, "version_number": row.version_number}


def save_badge_template(db: Session, event: Event, layout: TicketLayout, actor: User) -> dict:
    for element in layout.elements:
        if element.type == "image" and element.src:
            render.decode_image(element.src)
    number = badge_template(db, event)["version_number"] + 1
    row = BadgeTemplate(**_tenant(event), version_number=number, layout=layout.model_dump())
    db.add(row)
    db.flush()
    _audit(db, event, actor, "badge_template.save", "badge_template", row.id)
    return badge_template(db, event)


def preview_badge(event: Event, layout: TicketLayout) -> bytes:
    context = tickets.SAMPLE_CONTEXT | tickets._event_context(event)
    image = render.render_ticket(layout.model_dump(), context, "eventora-preview-not-a-ticket")
    return render.to_bytes([image], "png")


def print_badges(db: Session, event: Event, ticket_ids: list[uuid.UUID], actor: User) -> bytes:
    """One badge per PDF page, sized from the layout at 150 DPI."""
    template = badge_template(db, event)
    pages = []
    for ticket_id in dict.fromkeys(ticket_ids):
        ticket = tickets.get_ticket(db, event, ticket_id)
        registration = db.get(Registration, ticket.registration_id)
        if ticket.status != "active" or registration.status != "confirmed":
            raise AppError("not_printable", "Badges need an active, confirmed ticket", 409)
        context, token = tickets._ticket_context(db, event, ticket)
        photo = db.scalar(
            select(AttendeePhoto).where(AttendeePhoto.attendee_id == ticket.attendee_id)
        )
        pages.append(
            render.render_ticket(
                template["layout"], context, token, photo.data if photo else None
            )
        )
        db.add(
            PrintedBadge(
                **_tenant(event),
                attendee_id=ticket.attendee_id,
                ticket_id=ticket.id,
                template_version=template["version_number"],
                printed_by=actor.id,
            )
        )
        _audit(db, event, actor, "badge.print", "ticket", ticket.id)
    db.flush()
    return render.to_bytes(pages, "pdf")
