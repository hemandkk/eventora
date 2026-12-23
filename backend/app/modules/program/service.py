"""Speakers, schedule, sponsors, partners and exhibitors."""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.models import (
    AccessPoint,
    AccessRule,
    Attendee,
    AttendeeProfile,
    Event,
    Exhibitor,
    ExhibitorStaff,
    ProgramSession,
    RegistrationPackage,
    RegistrationParticipant,
    SessionSpeaker,
    Speaker,
    Sponsor,
    Ticket,
    User,
)
from app.modules.program.common import audit, encode, open_image, owned, tenant
from app.modules.program.schemas import ExhibitorWrite, SessionWrite, SpeakerWrite, SponsorWrite
from app.modules.tickets.render import qr_data_url

# Attendance scanning opens this long before a session starts.
EARLY_ENTRY = timedelta(minutes=30)

IMAGE_MODELS = {"speakers": Speaker, "sponsors": Sponsor, "exhibitors": Exhibitor}


def _fields(row, names: tuple[str, ...]) -> dict:
    return {name: getattr(row, name) for name in ("id", *names)} | {
        "has_image": row.image_type is not None,
        # Changes when the image does, so browsers drop their cached copy.
        "version": int(row.updated_at.timestamp()) if row.updated_at else 0,
    }


def speaker_out(row: Speaker) -> dict:
    return _fields(
        row,
        ("name", "designation", "organization", "bio", "links", "published", "sort_order"),
    )


def sponsor_out(row: Sponsor) -> dict:
    return _fields(row, ("kind", "name", "category", "website", "published", "sort_order"))


def exhibitor_out(row: Exhibitor) -> dict:
    return _fields(row, ("name", "booth", "description", "website", "published"))


def session_out(db: Session, row: ProgramSession) -> dict:
    speakers = db.execute(
        select(Speaker.id, Speaker.name, Speaker.published)
        .join(SessionSpeaker, SessionSpeaker.speaker_id == Speaker.id)
        .where(SessionSpeaker.session_id == row.id)
        .order_by(Speaker.sort_order, Speaker.name)
    )
    return {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "starts_at": row.starts_at,
        "ends_at": row.ends_at,
        "hall": row.hall,
        "capacity": row.capacity,
        "published": row.published,
        "access_point_id": row.access_point_id,
        "speakers": [
            {"id": item.id, "name": item.name, "published": item.published} for item in speakers
        ],
    }


def list_speakers(db: Session, event: Event, published: bool = False) -> list[Speaker]:
    query = select(Speaker).where(Speaker.event_id == event.id)
    if published:
        query = query.where(Speaker.published.is_(True))
    return list(db.scalars(query.order_by(Speaker.sort_order, Speaker.name)))


def list_sessions(db: Session, event: Event, published: bool = False) -> list[dict]:
    query = select(ProgramSession).where(ProgramSession.event_id == event.id)
    if published:
        query = query.where(ProgramSession.published.is_(True))
    rows = db.scalars(query.order_by(ProgramSession.starts_at, ProgramSession.title))
    return [session_out(db, row) for row in rows]


def list_sponsors(db: Session, event: Event, published: bool = False) -> list[Sponsor]:
    query = select(Sponsor).where(Sponsor.event_id == event.id)
    if published:
        query = query.where(Sponsor.published.is_(True))
    return list(db.scalars(query.order_by(Sponsor.sort_order, Sponsor.name)))


def list_exhibitors(db: Session, event: Event, published: bool = False) -> list[Exhibitor]:
    query = select(Exhibitor).where(Exhibitor.event_id == event.id)
    if published:
        query = query.where(Exhibitor.published.is_(True))
    return list(db.scalars(query.order_by(Exhibitor.name)))


def public_program(db: Session, event: Event) -> dict:
    speakers = list_speakers(db, event, published=True)
    visible = {row.id for row in speakers}
    sessions = list_sessions(db, event, published=True)
    for session in sessions:
        # Unpublished speakers stay hidden even on a published session.
        session["speakers"] = [
            {"id": item["id"], "name": item["name"]}
            for item in session["speakers"]
            if item["id"] in visible
        ]
        del session["access_point_id"], session["capacity"], session["published"]
    partners = list_sponsors(db, event, published=True)
    return {
        "speakers": [speaker_out(row) for row in speakers],
        "sessions": sessions,
        "sponsors": [sponsor_out(row) for row in partners if row.kind == "sponsor"],
        "partners": [sponsor_out(row) for row in partners if row.kind == "partner"],
        "exhibitors": [exhibitor_out(row) for row in list_exhibitors(db, event, published=True)],
    }


def save_speaker(
    db: Session, event: Event, payload: SpeakerWrite, actor: User, item_id: uuid.UUID | None = None
) -> dict:
    row = owned(db, event, Speaker, item_id, "Speaker") if item_id else Speaker(**tenant(event))
    for key, value in payload.model_dump(mode="json").items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit(db, event, actor, "speaker.save", "speaker", row.id)
    db.refresh(row)
    return speaker_out(row)


def save_sponsor(
    db: Session, event: Event, payload: SponsorWrite, actor: User, item_id: uuid.UUID | None = None
) -> dict:
    row = owned(db, event, Sponsor, item_id, "Sponsor") if item_id else Sponsor(**tenant(event))
    for key, value in payload.model_dump(mode="json").items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit(db, event, actor, "sponsor.save", "sponsor", row.id)
    db.refresh(row)
    return sponsor_out(row)


def _point_name(db: Session, event: Event, title: str, point_id: uuid.UUID | None) -> str:
    base = title[:74]
    taken = {
        name.lower()
        for row_id, name in db.execute(
            select(AccessPoint.id, AccessPoint.name).where(AccessPoint.event_id == event.id)
        )
        if row_id != point_id
    }
    name, number = base, 2
    while name.lower() in taken:
        name, number = f"{base} ({number})", number + 1
    return name


def _sync_attendance(db: Session, event: Event, row: ProgramSession, track: bool) -> None:
    """Attendance is an access point, so scanners, limits and reports work unchanged."""
    point = db.get(AccessPoint, row.access_point_id) if row.access_point_id else None
    if not track:
        if point:
            point.status = "inactive"
            row.access_point_id = None
        return
    created = point is None
    if created:
        point = AccessPoint(**tenant(event), kind="session")
    point.name = _point_name(db, event, row.title, point.id)
    point.location = row.hall
    point.opens_at = row.starts_at - EARLY_ENTRY
    point.closes_at = row.ends_at
    point.capacity = row.capacity
    point.status = "active"
    db.add(point)
    db.flush()
    row.access_point_id = point.id
    if created:
        # Every package may attend; the organizer can narrow this on the access page.
        for package_id in db.scalars(
            select(RegistrationPackage.id).where(RegistrationPackage.event_id == event.id)
        ):
            db.add(AccessRule(**tenant(event), access_point_id=point.id,
                              package_id=package_id, uses=1))


def save_session(
    db: Session, event: Event, payload: SessionWrite, actor: User, item_id: uuid.UUID | None = None
) -> dict:
    row = (
        owned(db, event, ProgramSession, item_id, "Session")
        if item_id
        else ProgramSession(**tenant(event))
    )
    for speaker_id in payload.speaker_ids:
        owned(db, event, Speaker, speaker_id, "Speaker")
    for key in ("title", "description", "starts_at", "ends_at", "hall", "capacity", "published"):
        setattr(row, key, getattr(payload, key))
    db.add(row)
    db.flush()
    for link in db.scalars(select(SessionSpeaker).where(SessionSpeaker.session_id == row.id)):
        db.delete(link)
    db.flush()
    for speaker_id in set(payload.speaker_ids):
        db.add(SessionSpeaker(**tenant(event), session_id=row.id, speaker_id=speaker_id))
    _sync_attendance(db, event, row, payload.track_attendance)
    db.flush()
    audit(db, event, actor, "session.save", "program_session", row.id)
    return session_out(db, row)


def delete_item(db: Session, event: Event, model, item_id: uuid.UUID, actor: User) -> None:
    row = owned(db, event, model, item_id, "Item")
    if model is ProgramSession:
        # Scans reference the access point, so it is switched off and kept.
        _sync_attendance(db, event, row, False)
    audit(db, event, actor, "program.delete", model.__tablename__, row.id)
    db.delete(row)
    db.flush()


def set_image(db: Session, event: Event, kind: str, item_id: uuid.UUID, data: bytes) -> None:
    model = IMAGE_MODELS[kind]
    row = owned(db, event, model, item_id, "Item")
    image = open_image(data)
    # Logos keep transparency; portraits are photographs.
    fmt = "JPEG" if model is Speaker else "PNG"
    row.image = encode(image, 800, fmt)
    row.image_type = f"image/{fmt.lower()}"
    db.flush()


def get_image(db: Session, event: Event, kind: str, item_id: uuid.UUID, published: bool):
    model = IMAGE_MODELS.get(kind)
    if model is None:
        raise NotFoundError("Image not found")
    row = owned(db, event, model, item_id, "Image")
    if row.image_type is None or (published and not row.published):
        raise NotFoundError("Image not found")
    return row.image, row.image_type


# Exhibitors


def _staff(db: Session, exhibitor_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(ExhibitorStaff.id, ExhibitorStaff.participant_id, AttendeeProfile.full_name)
        .join(RegistrationParticipant, RegistrationParticipant.id == ExhibitorStaff.participant_id)
        .join(Attendee, Attendee.id == RegistrationParticipant.attendee_id)
        .join(AttendeeProfile, AttendeeProfile.attendee_id == Attendee.id)
        .where(ExhibitorStaff.exhibitor_id == exhibitor_id)
        .order_by(AttendeeProfile.full_name)
    ).all()
    codes = dict(
        db.execute(
            select(Ticket.participant_id, Ticket.ticket_code).where(
                Ticket.participant_id.in_([row.participant_id for row in rows]),
                Ticket.status == "active",
            )
        ).all()
    )
    return [
        {"id": row.id, "name": row.full_name, "ticket_code": codes.get(row.participant_id)}
        for row in rows
    ]


def exhibitor_admin(db: Session, row: Exhibitor) -> dict:
    slug = db.get(Event, row.event_id).slug
    url = f"{get_settings().frontend_url}/e/{slug}/booth/{row.booth_code}"
    return exhibitor_out(row) | {
        "booth_url": url,
        "booth_qr": qr_data_url(url),
        "staff_limit": row.staff_limit,
        "booth_code": row.booth_code,
        "visits": row.visits,
        "staff": _staff(db, row.id),
    }


def save_exhibitor(
    db: Session,
    event: Event,
    payload: ExhibitorWrite,
    actor: User,
    item_id: uuid.UUID | None = None,
) -> dict:
    row = (
        owned(db, event, Exhibitor, item_id, "Exhibitor")
        if item_id
        else Exhibitor(**tenant(event), booth_code=secrets.token_hex(8), visits=0)
    )
    for key, value in payload.model_dump(mode="json").items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit(db, event, actor, "exhibitor.save", "exhibitor", row.id)
    db.refresh(row)
    return exhibitor_admin(db, row)


def add_pass(
    db: Session, event: Event, exhibitor_id: uuid.UUID, ticket_code: str, actor: User
) -> dict:
    exhibitor = owned(db, event, Exhibitor, exhibitor_id, "Exhibitor")
    # Two people adding the last pass at once must not both succeed.
    db.execute(select(Exhibitor.id).where(Exhibitor.id == exhibitor.id).with_for_update())
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.event_id == event.id,
            Ticket.ticket_code == ticket_code.strip().upper(),
            Ticket.status == "active",
        )
    )
    if ticket is None:
        raise NotFoundError("No active ticket has that code")
    held = list(
        db.scalars(
            select(ExhibitorStaff.participant_id).where(
                ExhibitorStaff.exhibitor_id == exhibitor.id
            )
        )
    )
    if ticket.participant_id in held:
        raise ConflictError("This person already has a pass for the booth")
    if len(held) >= exhibitor.staff_limit:
        raise ConflictError("This booth has no passes left")
    db.add(ExhibitorStaff(**tenant(event), exhibitor_id=exhibitor.id,
                          participant_id=ticket.participant_id))
    db.flush()
    audit(db, event, actor, "exhibitor.pass.add", "exhibitor", exhibitor.id,
          ticket=ticket.ticket_code)
    return exhibitor_admin(db, exhibitor)


def remove_pass(db: Session, event: Event, pass_id: uuid.UUID, actor: User) -> None:
    row = owned(db, event, ExhibitorStaff, pass_id, "Pass")
    audit(db, event, actor, "exhibitor.pass.remove", "exhibitor", row.exhibitor_id)
    db.delete(row)
    db.flush()


def visit_booth(db: Session, event: Event, booth_code: str) -> dict:
    row = db.scalar(
        select(Exhibitor)
        .where(
            Exhibitor.event_id == event.id,
            Exhibitor.booth_code == booth_code,
            Exhibitor.published.is_(True),
        )
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("Booth not found")
    row.visits += 1
    db.flush()
    db.refresh(row)
    return exhibitor_out(row)
