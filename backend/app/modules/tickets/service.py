import secrets
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.security import derive_token, hash_token, utcnow
from app.models import (
    AttendeeCredential,
    AttendeeProfile,
    ConfirmationTemplateVersion,
    Event,
    Registration,
    RegistrationPackage,
    RegistrationParticipant,
    Ticket,
    TicketTemplate,
    TicketTemplateVersion,
    User,
)
from app.modules.audit.service import write_audit
from app.modules.tickets import render
from app.modules.tickets.schemas import (
    ConfirmationTemplateWrite,
    TicketLayout,
    TicketTemplateWrite,
)

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

DEFAULT_CONFIRMATION = {
    "subject": "You are registered for {{event_name}}",
    "heading": "Registration confirmed",
    "body": (
        "Hello {{attendee_name}},\n\nYour registration {{registration_id}} for {{event_name}} "
        "is confirmed. Keep your ticket QR code ready at the entrance."
    ),
    "include_qr": True,
}

SAMPLE_CONTEXT = {
    "attendee_name": "Sample Attendee",
    "attendee_id": "ATT-000001",
    "registration_id": "REG-000001",
    "ticket_id": "TKT-SAMPLE01",
    "package": "General admission",
    "company": "Eventora",
}


def _tenant(event: Event) -> dict:
    return {"organization_id": event.organization_id, "event_id": event.id}


def _audit(db: Session, event: Event, actor: User | None, action: str, kind: str, resource_id) -> None:
    write_audit(
        db,
        action=action,
        resource_type=kind,
        actor_user_id=actor.id if actor else None,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(resource_id),
    )


# Ticket templates


def _add_version(db: Session, event: Event, template: TicketTemplate, layout: dict) -> None:
    latest = db.scalar(
        select(func.max(TicketTemplateVersion.version_number)).where(
            TicketTemplateVersion.template_id == template.id
        )
    )
    version = TicketTemplateVersion(
        **_tenant(event), template_id=template.id, version_number=(latest or 0) + 1, layout=layout
    )
    db.add(version)
    db.flush()
    template.current_version_id = version.id


def default_template(db: Session, event: Event) -> TicketTemplate:
    template = db.scalar(
        select(TicketTemplate).where(
            TicketTemplate.event_id == event.id, TicketTemplate.is_default.is_(True)
        )
    )
    if template is None:
        template = TicketTemplate(**_tenant(event), name="Standard ticket", is_default=True)
        db.add(template)
        db.flush()
        _add_version(db, event, template, render.DEFAULT_TICKET_LAYOUT)
        db.flush()
    return template


def serialize_template(db: Session, template: TicketTemplate) -> dict:
    version = db.get(TicketTemplateVersion, template.current_version_id)
    return {
        "id": template.id,
        "name": template.name,
        "category": template.category,
        "is_default": template.is_default,
        "current_version_id": template.current_version_id,
        "version_number": version.version_number,
        "layout": version.layout,
    }


def list_templates(db: Session, event: Event) -> list[dict]:
    default_template(db, event)
    rows = db.scalars(
        select(TicketTemplate)
        .where(TicketTemplate.event_id == event.id)
        .order_by(TicketTemplate.created_at)
    )
    return [serialize_template(db, item) for item in rows]


def _check_layout(layout: TicketLayout) -> dict:
    if not any(element.type == "qr" for element in layout.elements):
        raise AppError("qr_required", "A ticket layout needs a QR code element", 400)
    for element in layout.elements:
        if element.type == "image" and element.src:
            render.decode_image(element.src)
    return layout.model_dump()


def save_template(
    db: Session,
    event: Event,
    payload: TicketTemplateWrite,
    actor: User,
    template_id: uuid.UUID | None = None,
) -> dict:
    fallback = default_template(db, event)
    layout = _check_layout(payload.layout)
    if template_id is None:
        template = TicketTemplate(**_tenant(event), name=payload.name, is_default=False)
        db.add(template)
        db.flush()
    else:
        template = db.get(TicketTemplate, template_id)
        if template is None or template.event_id != event.id:
            raise NotFoundError("Ticket template not found")
    template.name = payload.name
    template.category = payload.category
    if payload.is_default and fallback.id != template.id:
        fallback.is_default = False
        template.is_default = True
    # Saving always adds a version; issued tickets keep pointing at the old one.
    _add_version(db, event, template, layout)
    _audit(db, event, actor, "ticket_template.save", "ticket_template", template.id)
    db.flush()
    return serialize_template(db, template)


def _event_context(event: Event) -> dict[str, str]:
    date = "Date to be announced"
    if event.starts_at:
        try:
            zone = ZoneInfo(event.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            zone = ZoneInfo("UTC")
        date = event.starts_at.astimezone(zone).strftime("%d %b %Y, %H:%M")
    return {
        "event_name": event.title,
        "date": date,
        "venue": event.venue or event.location or "Venue to be announced",
    }


def preview_template(event: Event, layout: TicketLayout) -> bytes:
    context = SAMPLE_CONTEXT | _event_context(event)
    image = render.render_ticket(_check_layout(layout), context, "eventora-preview-not-a-ticket")
    return render.to_bytes([image], "png")


# Tickets and credentials


def _new_ticket_code(db: Session, event: Event) -> str:
    while True:
        code = "TKT-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if not db.scalar(
            select(Ticket.id).where(Ticket.event_id == event.id, Ticket.ticket_code == code)
        ):
            return code


def _credential_token(credential_id: uuid.UUID) -> str:
    return derive_token("credential", credential_id)


def _issue(db: Session, event: Event, registration: Registration, participant) -> Ticket:
    package = db.get(RegistrationPackage, registration.package_id)
    template = None
    if package and package.ticket_template_id:
        template = db.get(TicketTemplate, package.ticket_template_id)
    if template is None or template.event_id != event.id:
        template = default_template(db, event)
    ticket = Ticket(
        **_tenant(event),
        ticket_code=_new_ticket_code(db, event),
        attendee_id=participant.attendee_id,
        registration_id=registration.id,
        participant_id=participant.id,
        package_id=registration.package_id,
        template_version_id=template.current_version_id,
        status="active",
    )
    db.add(ticket)
    db.flush()
    credential_id = uuid.uuid4()
    db.add(
        AttendeeCredential(
            **_tenant(event),
            id=credential_id,
            attendee_id=ticket.attendee_id,
            ticket_id=ticket.id,
            credential_type="qr",
            token_hash=hash_token(_credential_token(credential_id)),
            status="active",
            issued_at=utcnow(),
        )
    )
    db.flush()
    return ticket


def issue_tickets(
    db: Session, event: Event, registration: Registration, actor: User | None = None
) -> list[Ticket]:
    """Issue one active ticket per participant. Safe to call repeatedly."""
    if registration.status != "confirmed":
        raise AppError("not_confirmed", "Tickets are issued only for confirmed registrations", 409)
    # Lock the registration so concurrent confirmations cannot double-issue.
    db.execute(select(Registration.id).where(Registration.id == registration.id).with_for_update())
    issued = []
    participants = db.scalars(
        select(RegistrationParticipant).where(
            RegistrationParticipant.registration_id == registration.id
        )
    )
    for participant in list(participants):
        exists = db.scalar(
            select(Ticket.id).where(
                Ticket.participant_id == participant.id, Ticket.status == "active"
            )
        )
        if not exists:
            ticket = _issue(db, event, registration, participant)
            _audit(db, event, actor, "ticket.issue", "ticket", ticket.id)
            issued.append(ticket)
    return issued


def revoke_ticket(db: Session, event: Event, ticket: Ticket, actor: User | None) -> None:
    ticket.status = "revoked"
    for credential in db.scalars(
        select(AttendeeCredential).where(
            AttendeeCredential.ticket_id == ticket.id, AttendeeCredential.status == "active"
        )
    ):
        credential.status = "revoked"
        credential.revoked_at = utcnow()
    _audit(db, event, actor, "ticket.revoke", "ticket", ticket.id)
    db.flush()


def get_ticket(db: Session, event: Event, ticket_id: uuid.UUID) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.event_id != event.id:
        raise NotFoundError("Ticket not found")
    return ticket


def reissue_ticket(db: Session, event: Event, ticket: Ticket, actor: User) -> dict:
    registration = db.get(Registration, ticket.registration_id)
    if ticket.status != "active" or registration.status != "confirmed":
        raise AppError("cannot_reissue", "Only active tickets can be reissued", 409)
    participant = db.get(RegistrationParticipant, ticket.participant_id)
    revoke_ticket(db, event, ticket, actor)
    replacement = _issue(db, event, registration, participant)
    _audit(db, event, actor, "ticket.reissue", "ticket", replacement.id)
    return serialize_ticket(db, replacement)


def serialize_ticket(db: Session, ticket: Ticket) -> dict:
    profile = db.scalar(
        select(AttendeeProfile).where(AttendeeProfile.attendee_id == ticket.attendee_id)
    )
    registration = db.get(Registration, ticket.registration_id)
    package = db.get(RegistrationPackage, ticket.package_id)
    version = db.get(TicketTemplateVersion, ticket.template_version_id)
    return {
        "id": ticket.id,
        "ticket_code": ticket.ticket_code,
        "status": ticket.status,
        "attendee_id": ticket.attendee_id,
        "attendee_name": profile.full_name if profile else "",
        "registration_id": ticket.registration_id,
        "registration_code": registration.registration_code,
        "package_name": package.name if package else None,
        "template_version_id": ticket.template_version_id,
        "template_version_number": version.version_number,
        "created_at": ticket.created_at,
    }


def list_tickets(db: Session, event: Event, registration_id: uuid.UUID | None = None) -> list[dict]:
    stmt = select(Ticket).where(Ticket.event_id == event.id)
    if registration_id:
        stmt = stmt.where(Ticket.registration_id == registration_id)
    return [serialize_ticket(db, item) for item in db.scalars(stmt.order_by(Ticket.created_at.desc()))]


def _ticket_context(db: Session, event: Event, ticket: Ticket) -> tuple[dict[str, str], str]:
    profile = db.scalar(
        select(AttendeeProfile).where(AttendeeProfile.attendee_id == ticket.attendee_id)
    )
    data = serialize_ticket(db, ticket)
    context = _event_context(event) | {
        "attendee_name": data["attendee_name"],
        "attendee_id": _attendee_code(db, ticket.attendee_id),
        "registration_id": data["registration_code"],
        "ticket_id": ticket.ticket_code,
        "package": data["package_name"] or "",
        "company": (profile.company if profile else None) or "",
    }
    credential = db.scalar(
        select(AttendeeCredential).where(
            AttendeeCredential.ticket_id == ticket.id, AttendeeCredential.status == "active",
            AttendeeCredential.credential_type == "qr"
        )
    )
    if credential is None:
        raise AppError("ticket_revoked", "This ticket has been revoked", 409)
    return context, _credential_token(credential.id)


def _attendee_code(db: Session, attendee_id: uuid.UUID) -> str:
    from app.models import Attendee

    return db.get(Attendee, attendee_id).attendee_code


def ticket_file(db: Session, event: Event, ticket: Ticket, fmt: str) -> bytes:
    if ticket.status != "active":
        raise AppError("ticket_revoked", "This ticket has been revoked", 409)
    context, token = _ticket_context(db, event, ticket)
    layout = db.get(TicketTemplateVersion, ticket.template_version_id).layout
    return render.to_bytes([render.render_ticket(layout, context, token)], fmt)


# Confirmation templates


def current_confirmation(db: Session, event: Event) -> dict:
    row = db.scalar(
        select(ConfirmationTemplateVersion)
        .where(ConfirmationTemplateVersion.event_id == event.id)
        .order_by(ConfirmationTemplateVersion.version_number.desc())
    )
    if row is None:
        return {**DEFAULT_CONFIRMATION, "version_number": 0}
    return {
        "subject": row.subject,
        "heading": row.heading,
        "body": row.body,
        "include_qr": row.include_qr,
        "version_number": row.version_number,
    }


def save_confirmation(
    db: Session, event: Event, payload: ConfirmationTemplateWrite, actor: User
) -> dict:
    number = current_confirmation(db, event)["version_number"] + 1
    row = ConfirmationTemplateVersion(**_tenant(event), version_number=number, **payload.model_dump())
    db.add(row)
    db.flush()
    _audit(db, event, actor, "confirmation_template.save", "confirmation_template", row.id)
    return current_confirmation(db, event)


def _confirmation_pages(template: dict, context: dict[str, str], codes: list[tuple[str, str]]):
    details = [
        ("Event", context["event_name"]),
        ("Date", context["date"]),
        ("Venue", context["venue"]),
        ("Attendee", context["attendee_name"]),
        ("Attendee ID", context["attendee_id"]),
        ("Registration ID", context["registration_id"]),
        ("Ticket ID", context["ticket_id"]),
        ("Package", context["package"]),
    ]
    return render.render_confirmation(
        heading=render.fill(template["heading"], context),
        body=render.fill(template["body"], context),
        details=details,
        codes=codes if template["include_qr"] else [],
    )


def preview_confirmation(event: Event, payload: ConfirmationTemplateWrite) -> bytes:
    context = SAMPLE_CONTEXT | _event_context(event)
    pages = _confirmation_pages(
        payload.model_dump(), context, [("Sample ticket", "eventora-preview-not-a-ticket")]
    )
    return render.to_bytes(pages, "png")


def confirmation_pdf(db: Session, event: Event, registration: Registration) -> bytes:
    if registration.status != "confirmed":
        raise AppError("not_confirmed", "A confirmation is available once confirmed", 409)
    tickets = list(
        db.scalars(
            select(Ticket)
            .join(RegistrationParticipant, RegistrationParticipant.id == Ticket.participant_id)
            .where(Ticket.registration_id == registration.id, Ticket.status == "active")
            # The primary participant leads the document.
            .order_by(RegistrationParticipant.role.desc(), Ticket.created_at)
        )
    )
    if not tickets:
        raise AppError("no_tickets", "No active tickets for this registration", 409)
    contexts = [_ticket_context(db, event, ticket) for ticket in tickets]
    codes = [
        (f"{context['attendee_name']}\n{context['ticket_id']}", token) for context, token in contexts
    ]
    pages = _confirmation_pages(current_confirmation(db, event), contexts[0][0], codes)
    return render.to_bytes(pages, "pdf")
