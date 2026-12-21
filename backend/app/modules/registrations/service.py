import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.security import utcnow
from app.models import (
    Event,
    FormField,
    FormResponse,
    FormVersion,
    PackageEntitlement,
    Registration,
    RegistrationForm,
    RegistrationPackage,
    RegistrationParticipant,
    RegistrationStatusHistory,
    User,
)
from app.modules.attendees.identity import next_code
from app.modules.attendees.schemas import AttendeeCreate
from app.modules.attendees.service import create_attendee_record, serialize_attendee
from app.modules.audit.service import write_audit
from app.modules.microsites.service import ensure_event_foundation, get_settings
from app.modules.registrations.schemas import (
    FormDraftUpdate,
    PackageCreate,
    PackageUpdate,
    PersonInput,
    RegistrationCreate,
)

FIELD_TYPES = {
    "text",
    "email",
    "phone",
    "number",
    "date",
    "dropdown",
    "radio",
    "checkbox",
    "textarea",
    "file",
    "image",
    "multiple_images",
    "signature",
    "heading",
    "description",
    "divider",
}
PACKAGE_TYPES = {
    "free",
    "paid",
    "paid_companion",
    "group",
    "vip",
    "student",
    "speaker",
    "exhibitor",
    "staff",
    "custom",
}
DEFAULT_FIELDS = [
    ("full_name", "text", "Full name", True, "both"),
    ("email", "email", "Email", True, "both"),
    ("phone", "phone", "Phone", False, "both"),
    ("company", "text", "Company", False, "primary"),
]


def serialize_package(db: Session, package: RegistrationPackage) -> dict:
    entitlements = [
        item.entitlement_type
        for item in db.scalars(select(PackageEntitlement).where(PackageEntitlement.package_id == package.id))
    ]
    return {
        "id": package.id,
        "event_id": package.event_id,
        "name": package.name,
        "package_type": package.package_type,
        "price": package.price,
        "currency": package.currency,
        "quantity": package.quantity,
        "sold_count": package.sold_count,
        "companion_limit": package.companion_limit,
        "min_group_size": package.min_group_size,
        "max_group_size": package.max_group_size,
        "visibility": package.visibility,
        "status": package.status,
        "entitlements": entitlements,
    }


def _json_safe(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def serialize_field(field: FormField) -> dict:
    return {
        "id": field.id,
        "field_key": field.field_key,
        "field_type": field.field_type,
        "label": field.label,
        "required": field.required,
        "validation": field.validation,
        "conditions": field.conditions,
        "options": field.options,
        "sort_order": field.sort_order,
        "package_id": field.package_id,
        "applies_to": field.applies_to,
    }


def latest_version(db: Session, form: RegistrationForm) -> FormVersion | None:
    return db.scalar(
        select(FormVersion).where(FormVersion.form_id == form.id).order_by(FormVersion.version_number.desc())
    )


def published_version(db: Session, form: RegistrationForm) -> FormVersion | None:
    if form.current_version_id:
        version = db.get(FormVersion, form.current_version_id)
        if version:
            return version
    return db.scalar(
        select(FormVersion)
        .where(FormVersion.form_id == form.id, FormVersion.published_at.is_not(None))
        .order_by(FormVersion.version_number.desc())
    )


def serialize_form(db: Session, form: RegistrationForm, version: FormVersion | None = None) -> dict:
    version = version or latest_version(db, form)
    fields = []
    if version:
        fields = [
            serialize_field(field)
            for field in db.scalars(
                select(FormField).where(FormField.form_version_id == version.id).order_by(FormField.sort_order)
            )
        ]
    return {
        "id": form.id,
        "event_id": form.event_id,
        "name": form.name,
        "current_version_id": form.current_version_id,
        "version_number": version.version_number if version else None,
        "published_at": version.published_at if version else None,
        "fields": fields,
    }


def _add_fields(db: Session, event: Event, version: FormVersion, fields: list[dict]) -> None:
    for index, item in enumerate(fields):
        if item["field_type"] not in FIELD_TYPES:
            raise AppError("invalid_field", f"Unsupported field type: {item['field_type']}", 400)
        db.add(
            FormField(
                organization_id=event.organization_id,
                event_id=event.id,
                form_version_id=version.id,
                field_key=item["field_key"],
                field_type=item["field_type"],
                label=item["label"],
                required=item.get("required", False),
                validation=item.get("validation") or {},
                conditions=item.get("conditions") or {},
                options=item.get("options") or [],
                sort_order=item.get("sort_order", index),
                package_id=item.get("package_id"),
                applies_to=item.get("applies_to", "both"),
            )
        )
    db.flush()


def ensure_registration_foundation(db: Session, event: Event) -> None:
    ensure_event_foundation(db, event)
    package = db.scalar(select(RegistrationPackage).where(RegistrationPackage.event_id == event.id))
    if package is None:
        package = RegistrationPackage(
            organization_id=event.organization_id,
            event_id=event.id,
            name="General admission",
            package_type="free",
            price=Decimal(0),
            currency="INR",
            companion_limit=2,
            max_group_size=5,
            visibility="public",
            status="active",
        )
        db.add(package)
        db.flush()
        db.add(
            PackageEntitlement(
                organization_id=event.organization_id,
                event_id=event.id,
                package_id=package.id,
                entitlement_type="admission",
                quantity=1,
            )
        )
    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    if form is None:
        form = RegistrationForm(
            organization_id=event.organization_id,
            event_id=event.id,
            name="Registration",
        )
        db.add(form)
        db.flush()
        version = FormVersion(
            organization_id=event.organization_id,
            event_id=event.id,
            form_id=form.id,
            version_number=1,
            published_at=utcnow(),
            schema_snapshot={},
        )
        db.add(version)
        db.flush()
        _add_fields(
            db,
            event,
            version,
            [
                {
                    "field_key": key,
                    "field_type": field_type,
                    "label": label,
                    "required": required,
                    "applies_to": applies_to,
                }
                for key, field_type, label, required, applies_to in DEFAULT_FIELDS
            ],
        )
        version.schema_snapshot = _json_safe(serialize_form(db, form, version))
        form.current_version_id = version.id
    db.flush()


def list_packages(db: Session, event: Event, public_only: bool = False) -> list[dict]:
    ensure_registration_foundation(db, event)
    stmt = select(RegistrationPackage).where(RegistrationPackage.event_id == event.id)
    if public_only:
        stmt = stmt.where(RegistrationPackage.status == "active", RegistrationPackage.visibility == "public")
    return [serialize_package(db, item) for item in db.scalars(stmt.order_by(RegistrationPackage.created_at))]


def create_package(db: Session, event: Event, payload: PackageCreate, actor: User) -> dict:
    ensure_registration_foundation(db, event)
    if payload.package_type not in PACKAGE_TYPES:
        raise AppError("invalid_package", "Unsupported package type", 400)
    package = RegistrationPackage(
        organization_id=event.organization_id,
        event_id=event.id,
        name=payload.name,
        package_type=payload.package_type,
        price=payload.price,
        currency=payload.currency,
        quantity=payload.quantity,
        companion_limit=payload.companion_limit,
        min_group_size=payload.min_group_size,
        max_group_size=payload.max_group_size,
        visibility=payload.visibility,
        status=payload.status,
    )
    db.add(package)
    db.flush()
    for entitlement in payload.entitlements:
        db.add(
            PackageEntitlement(
                organization_id=event.organization_id,
                event_id=event.id,
                package_id=package.id,
                entitlement_type=entitlement,
            )
        )
    write_audit(
        db,
        action="package.create",
        resource_type="registration_package",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(package.id),
    )
    db.flush()
    return serialize_package(db, package)


def update_package(db: Session, event: Event, package_id: uuid.UUID, payload: PackageUpdate, actor: User) -> dict:
    package = db.get(RegistrationPackage, package_id)
    if package is None or package.event_id != event.id:
        raise NotFoundError("Package not found")
    data = payload.model_dump(exclude_unset=True)
    entitlements = data.pop("entitlements", None)
    for key, value in data.items():
        setattr(package, key, value)
    if entitlements is not None:
        for item in db.scalars(select(PackageEntitlement).where(PackageEntitlement.package_id == package.id)):
            db.delete(item)
        db.flush()
        for entitlement in entitlements:
            db.add(
                PackageEntitlement(
                    organization_id=event.organization_id,
                    event_id=event.id,
                    package_id=package.id,
                    entitlement_type=entitlement,
                )
            )
    write_audit(
        db,
        action="package.update",
        resource_type="registration_package",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(package.id),
    )
    db.flush()
    return serialize_package(db, package)


def get_form(db: Session, event: Event) -> dict:
    ensure_registration_foundation(db, event)
    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    if form is None:
        raise NotFoundError("Form not found")
    return serialize_form(db, form)


def save_form_draft(db: Session, event: Event, payload: FormDraftUpdate, actor: User) -> dict:
    ensure_registration_foundation(db, event)
    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    if form is None:
        raise NotFoundError("Form not found")
    if payload.name:
        form.name = payload.name
    current = latest_version(db, form)
    next_number = 1 if current is None else current.version_number + 1
    version = FormVersion(
        organization_id=event.organization_id,
        event_id=event.id,
        form_id=form.id,
        version_number=next_number,
        schema_snapshot={},
    )
    db.add(version)
    db.flush()
    _add_fields(db, event, version, [field.model_dump() for field in payload.fields])
    version.schema_snapshot = _json_safe(serialize_form(db, form, version))
    write_audit(
        db,
        action="form.draft.save",
        resource_type="registration_form",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(form.id),
    )
    db.flush()
    return serialize_form(db, form, version)


def publish_form(db: Session, event: Event, actor: User) -> dict:
    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    if form is None:
        raise NotFoundError("Form not found")
    version = latest_version(db, form)
    if version is None:
        raise AppError("form_empty", "Create form fields before publishing", 400)
    version.published_at = utcnow()
    form.current_version_id = version.id
    write_audit(
        db,
        action="form.publish",
        resource_type="registration_form",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(form.id),
    )
    db.flush()
    return serialize_form(db, form, version)


def _history(db: Session, event: Event, registration: Registration, to_status: str, actor: User | None) -> None:
    db.add(
        RegistrationStatusHistory(
            organization_id=event.organization_id,
            event_id=event.id,
            registration_id=registration.id,
            from_status=registration.status if registration.status != to_status else None,
            to_status=to_status,
            changed_by=actor.id if actor else None,
            created_at=utcnow(),
        )
    )


def serialize_registration(db: Session, registration: Registration) -> dict:
    from app.models import Attendee
    from app.models import RegistrationPackage as Package

    package = db.get(Package, registration.package_id)
    primary = serialize_attendee(db, db.get(Attendee, registration.primary_attendee_id))
    participants = []
    for participant in db.scalars(
        select(RegistrationParticipant).where(RegistrationParticipant.registration_id == registration.id)
    ):
        attendee = db.get(Attendee, participant.attendee_id)
        participants.append(
            {
                "id": participant.id,
                "role": participant.role,
                "attendee": serialize_attendee(db, attendee) if attendee else None,
            }
        )
    return {
        "id": registration.id,
        "event_id": registration.event_id,
        "registration_code": registration.registration_code,
        "package_id": registration.package_id,
        "primary_attendee_id": registration.primary_attendee_id,
        "registration_type": registration.registration_type,
        "status": registration.status,
        "payment_status": registration.payment_status,
        "form_version_id": registration.form_version_id,
        "total_amount": registration.total_amount,
        "currency": registration.currency,
        "created_at": registration.created_at,
        "primary_name": primary["full_name"],
        "package_name": package.name if package else None,
        "participants": participants,
    }


def _person_payload(person: PersonInput) -> AttendeeCreate:
    return AttendeeCreate(
        full_name=person.full_name,
        email=person.email,
        phone=person.phone,
        company=person.company,
        designation=person.designation,
        country=person.country,
        custom_attributes=person.answers,
    )


def _validate_answers(fields: list[FormField], person: PersonInput, role: str, package_id: uuid.UUID) -> None:
    answers = {
        "full_name": person.full_name,
        "email": str(person.email) if person.email else None,
        "phone": person.phone,
        "company": person.company,
        **(person.answers or {}),
    }
    for field in fields:
        if field.package_id and field.package_id != package_id:
            continue
        if field.applies_to not in {role, "both"}:
            continue
        if field.field_type in {"heading", "description", "divider"}:
            continue
        value = answers.get(field.field_key)
        if field.required and (value is None or value == "" or value == []):
            raise AppError("validation_error", f"{field.label} is required", 400)


def create_registration(
    db: Session,
    event: Event,
    payload: RegistrationCreate,
    *,
    actor: User | None = None,
    public: bool = False,
    idempotency_key: str | None = None,
) -> dict:
    ensure_registration_foundation(db, event)
    if idempotency_key:
        existing = db.scalar(
            select(Registration).where(
                Registration.event_id == event.id, Registration.idempotency_key == idempotency_key
            )
        )
        if existing:
            return serialize_registration(db, existing)
    if payload.external_registration_id:
        existing = db.scalar(
            select(Registration).where(
                Registration.event_id == event.id,
                Registration.source == payload.source,
                Registration.external_registration_id == payload.external_registration_id,
            )
        )
        if existing:
            return serialize_registration(db, existing)

    settings = get_settings(db, event)
    if public:
        if event.status != "published" or event.visibility not in {"public", "unlisted"}:
            raise NotFoundError("Event not found")
        if not settings.registration_open:
            raise AppError("registration_closed", "Registration is closed", 400)

    package = db.scalar(
        select(RegistrationPackage)
        .where(RegistrationPackage.id == payload.package_id, RegistrationPackage.event_id == event.id)
        .with_for_update()
    )
    if package is None or package.status != "active":
        raise NotFoundError("Package not found")
    if public and package.visibility != "public":
        raise NotFoundError("Package not found")
    if package.quantity is not None and package.sold_count >= package.quantity:
        raise AppError("sold_out", "This package is sold out", 409)

    companions = payload.companions or []
    party_size = 1 + len(companions)
    if len(companions) > package.companion_limit:
        raise AppError("companion_limit", "Companion limit exceeded", 400)
    if payload.registration_type == "group" and not (package.min_group_size <= party_size <= package.max_group_size):
        raise AppError("group_size", "Group size is outside the package limits", 400)

    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    version = published_version(db, form) if form else None
    fields = []
    if version:
        fields = list(db.scalars(select(FormField).where(FormField.form_version_id == version.id)))
        _validate_answers(fields, payload.primary, "primary", package.id)
        for companion in companions:
            _validate_answers(fields, companion, "companion", package.id)

    primary, primary_reused = create_attendee_record(
        db,
        event,
        _person_payload(payload.primary),
        actor=actor,
        source=payload.source,
        external_attendee_id=payload.primary.external_attendee_id,
    )
    companion_attendees = []
    seen_ids = {primary.id}
    reused_count = 1 if primary_reused else 0
    for companion in companions:
        attendee, reused = create_attendee_record(
            db,
            event,
            _person_payload(companion),
            actor=actor,
            source=payload.source,
            external_attendee_id=companion.external_attendee_id,
        )
        if attendee.id in seen_ids:
            raise AppError("duplicate_participant", "Each participant needs an individual identity", 400)
        seen_ids.add(attendee.id)
        if reused:
            reused_count += 1
        companion_attendees.append(attendee)

    complimentary = payload.complimentary or payload.registration_type == "complimentary"
    paid = package.price > 0 and not complimentary
    if paid:
        status = "pending_payment"
        payment_status = "pending"
    elif settings.approval_required and public:
        status = "pending_approval"
        payment_status = "not_required"
    else:
        status = "confirmed"
        payment_status = "not_required"

    registration = Registration(
        organization_id=event.organization_id,
        event_id=event.id,
        registration_code=next_code(db, event.id, "REG", Registration, Registration.registration_code),
        package_id=package.id,
        primary_attendee_id=primary.id,
        registration_type="complimentary" if complimentary else payload.registration_type,
        status=status,
        payment_status=payment_status,
        form_version_id=version.id if version else None,
        source=payload.source,
        created_by_user_id=actor.id if actor else None,
        external_registration_id=payload.external_registration_id,
        idempotency_key=idempotency_key,
        total_amount=Decimal(0) if complimentary else package.price * party_size,
        currency=package.currency,
    )
    db.add(registration)
    db.flush()
    primary_participant = RegistrationParticipant(
        organization_id=event.organization_id,
        event_id=event.id,
        registration_id=registration.id,
        attendee_id=primary.id,
        role="primary",
    )
    db.add(primary_participant)
    db.flush()
    if version:
        db.add(
            FormResponse(
                organization_id=event.organization_id,
                event_id=event.id,
                registration_id=registration.id,
                participant_id=primary_participant.id,
                form_version_id=version.id,
                answers=payload.primary.answers
                | {
                    "full_name": payload.primary.full_name,
                    "email": str(payload.primary.email) if payload.primary.email else None,
                    "phone": payload.primary.phone,
                    "company": payload.primary.company,
                },
            )
        )
    for attendee, companion in zip(companion_attendees, companions, strict=True):
        participant = RegistrationParticipant(
            organization_id=event.organization_id,
            event_id=event.id,
            registration_id=registration.id,
            attendee_id=attendee.id,
            role="companion",
        )
        db.add(participant)
        db.flush()
        if version:
            db.add(
                FormResponse(
                    organization_id=event.organization_id,
                    event_id=event.id,
                    registration_id=registration.id,
                    participant_id=participant.id,
                    form_version_id=version.id,
                    answers=companion.answers
                    | {
                        "full_name": companion.full_name,
                        "email": str(companion.email) if companion.email else None,
                        "phone": companion.phone,
                    },
                )
            )
    if status == "confirmed":
        package.sold_count += party_size
    _history(db, event, registration, status, actor)
    write_audit(
        db,
        action="registration.create",
        resource_type="registration",
        actor_user_id=actor.id if actor else None,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(registration.id),
    )
    db.flush()
    result = serialize_registration(db, registration)
    result["reused_attendees"] = reused_count
    return result


def list_registrations(db: Session, event: Event) -> list[dict]:
    ensure_registration_foundation(db, event)
    rows = list(
        db.scalars(
            select(Registration).where(Registration.event_id == event.id).order_by(Registration.created_at.desc())
        )
    )
    return [serialize_registration(db, item) for item in rows]


def get_registration(db: Session, event: Event, registration_id: uuid.UUID) -> dict:
    registration = db.get(Registration, registration_id)
    if registration is None or registration.event_id != event.id:
        raise NotFoundError("Registration not found")
    return serialize_registration(db, registration)


def update_registration_status(
    db: Session, event: Event, registration_id: uuid.UUID, status: str, actor: User, note: str | None = None
) -> dict:
    registration = db.get(Registration, registration_id)
    if registration is None or registration.event_id != event.id:
        raise NotFoundError("Registration not found")
    allowed = {"confirmed", "cancelled", "pending_approval"}
    if status not in allowed:
        raise AppError("invalid_status", "Unsupported registration status", 400)
    previous = registration.status
    if previous == status:
        return serialize_registration(db, registration)
    package = db.get(RegistrationPackage, registration.package_id)
    party_size = len(
        list(db.scalars(select(RegistrationParticipant).where(RegistrationParticipant.registration_id == registration.id)))
    )
    if status == "confirmed" and previous != "confirmed" and package:
        package.sold_count += party_size
        registration.payment_status = (
            "not_required" if registration.payment_status == "not_required" else registration.payment_status
        )
    if previous == "confirmed" and status == "cancelled" and package and package.sold_count >= party_size:
        package.sold_count -= party_size
    registration.status = status
    db.add(
        RegistrationStatusHistory(
            organization_id=event.organization_id,
            event_id=event.id,
            registration_id=registration.id,
            from_status=previous,
            to_status=status,
            changed_by=actor.id,
            note=note,
            created_at=utcnow(),
        )
    )
    write_audit(
        db,
        action="registration.status.update",
        resource_type="registration",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(registration.id),
        metadata={"from": previous, "to": status},
    )
    db.flush()
    return serialize_registration(db, registration)


def event_registration_dashboard(db: Session, event: Event) -> dict:
    ensure_registration_foundation(db, event)
    from app.models import Attendee, AttendeeMatchCandidate

    registrations = list(db.scalars(select(Registration).where(Registration.event_id == event.id)))
    attendees = list(db.scalars(select(Attendee).where(Attendee.event_id == event.id, Attendee.status == "active")))
    pending_matches = list(
        db.scalars(
            select(AttendeeMatchCandidate).where(
                AttendeeMatchCandidate.event_id == event.id, AttendeeMatchCandidate.status == "pending"
            )
        )
    )
    return {
        "registrations": len(registrations),
        "attendees": len(attendees),
        "confirmed": len([item for item in registrations if item.status == "confirmed"]),
        "pending_payment": len([item for item in registrations if item.status == "pending_payment"]),
        "pending_approval": len([item for item in registrations if item.status == "pending_approval"]),
        "duplicate_reviews": len(pending_matches),
    }


def dashboard_counts(db: Session, event_ids: list[uuid.UUID]) -> dict:
    if not event_ids:
        return {"registrations": 0, "attendees": 0}
    registrations = list(db.scalars(select(Registration).where(Registration.event_id.in_(event_ids))))
    from app.models import Attendee

    attendees = list(
        db.scalars(select(Attendee).where(Attendee.event_id.in_(event_ids), Attendee.status == "active"))
    )
    return {"registrations": len(registrations), "attendees": len(attendees)}


def public_event_or_404(db: Session, slug: str) -> Event:
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if event is None or event.status != "published" or event.visibility not in {"public", "unlisted"}:
        raise NotFoundError("Event not found")
    ensure_registration_foundation(db, event)
    return event


def public_registration_options(db: Session, slug: str) -> dict:
    event = public_event_or_404(db, slug)
    settings = get_settings(db, event)
    form = db.scalar(select(RegistrationForm).where(RegistrationForm.event_id == event.id))
    version = published_version(db, form) if form else None
    return {
        "event": {"title": event.title, "slug": event.slug, "public_path": f"/e/{event.slug}"},
        "registration_open": settings.registration_open,
        "packages": list_packages(db, event, public_only=True),
        "form": serialize_form(db, form, version) if form else None,
    }
