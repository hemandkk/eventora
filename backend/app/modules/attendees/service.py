import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.security import utcnow
from app.models import (
    AccessEntitlement,
    Attendee,
    AttendeeConsent,
    AttendeeCredential,
    AttendeeMatchCandidate,
    AttendeeMerge,
    AttendeeNote,
    AttendeePhoto,
    AttendeeProfile,
    CheckIn,
    Event,
    FaceProfile,
    FormResponse,
    PrintedBadge,
    Registration,
    RegistrationParticipant,
    Ticket,
    User,
)
from app.modules.attendees.identity import (
    bind_external_identity,
    match_attendee,
    next_code,
    normalize_email,
    normalize_phone,
    record_uncertain_matches,
)
from app.modules.attendees.schemas import AttendeeCreate, AttendeeUpdate, ConsentUpdate
from app.modules.audit.service import write_audit


def serialize_attendee(db: Session, attendee: Attendee) -> dict:
    profile = db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == attendee.id))
    return {
        "id": attendee.id,
        "event_id": attendee.event_id,
        "attendee_code": attendee.attendee_code,
        "status": attendee.status,
        "merged_into_attendee_id": attendee.merged_into_attendee_id,
        "full_name": profile.full_name if profile else "",
        "email": profile.email if profile else None,
        "phone": profile.phone if profile else None,
        "company": profile.company if profile else None,
        "designation": profile.designation if profile else None,
        "country": profile.country if profile else None,
        "photo_key": profile.photo_key if profile else None,
        "custom_attributes": profile.custom_attributes if profile else {},
        "created_at": attendee.created_at,
    }


def get_attendee(db: Session, event: Event, attendee_id: uuid.UUID) -> Attendee:
    attendee = db.get(Attendee, attendee_id)
    if attendee is None or attendee.event_id != event.id:
        raise NotFoundError("Attendee not found")
    return attendee


def list_attendees(db: Session, event: Event, query: str | None = None) -> list[dict]:
    stmt = (
        select(Attendee, AttendeeProfile)
        .join(AttendeeProfile, AttendeeProfile.attendee_id == Attendee.id)
        .where(Attendee.event_id == event.id, Attendee.status != "merged")
        .order_by(Attendee.created_at.desc())
    )
    if query:
        like = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Attendee.attendee_code.ilike(like),
                AttendeeProfile.full_name.ilike(like),
                AttendeeProfile.email.ilike(like),
                AttendeeProfile.phone.ilike(like),
                AttendeeProfile.company.ilike(like),
            )
        )
    rows = db.execute(stmt).all()
    return [serialize_attendee(db, attendee) for attendee, _profile in rows]


def create_attendee_record(
    db: Session,
    event: Event,
    payload: AttendeeCreate,
    *,
    actor: User | None = None,
    source: str | None = None,
    external_attendee_id: str | None = None,
    allow_reuse: bool = True,
) -> tuple[Attendee, bool]:
    reused = False
    attendee = None
    uncertain: list = []
    if allow_reuse:
        attendee, uncertain = match_attendee(
            db,
            event,
            full_name=payload.full_name,
            email=str(payload.email) if payload.email else None,
            phone=payload.phone,
            source=source,
            external_attendee_id=external_attendee_id,
        )
    if attendee is None:
        attendee = Attendee(
            organization_id=event.organization_id,
            event_id=event.id,
            attendee_code=next_code(db, event.id, "ATT", Attendee, Attendee.attendee_code),
            status="active",
        )
        db.add(attendee)
        db.flush()
        db.add(
            AttendeeProfile(
                attendee_id=attendee.id,
                organization_id=event.organization_id,
                event_id=event.id,
                full_name=payload.full_name.strip(),
                email=str(payload.email) if payload.email else None,
                email_normalized=normalize_email(str(payload.email) if payload.email else None),
                phone=payload.phone,
                phone_normalized=normalize_phone(payload.phone),
                company=payload.company,
                designation=payload.designation,
                country=payload.country,
                photo_key=payload.photo_key,
                custom_attributes=payload.custom_attributes or {},
            )
        )
        db.flush()
        record_uncertain_matches(db, event, attendee, uncertain)
    else:
        reused = True
        profile = db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == attendee.id))
        if profile:
            if payload.company and not profile.company:
                profile.company = payload.company
            if payload.phone and not profile.phone:
                profile.phone = payload.phone
                profile.phone_normalized = normalize_phone(payload.phone)
            if payload.email and not profile.email:
                profile.email = str(payload.email)
                profile.email_normalized = normalize_email(str(payload.email))
    bind_external_identity(db, event, attendee, source, external_attendee_id)
    if actor:
        write_audit(
            db,
            action="attendee.reuse" if reused else "attendee.create",
            resource_type="attendee",
            actor_user_id=actor.id,
            organization_id=event.organization_id,
            event_id=event.id,
            resource_id=str(attendee.id),
        )
    db.flush()
    return attendee, reused


def update_attendee(db: Session, event: Event, attendee: Attendee, payload: AttendeeUpdate, actor: User) -> dict:
    profile = db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == attendee.id))
    if profile is None:
        raise NotFoundError("Attendee profile not found")
    data = payload.model_dump(exclude_unset=True)
    status = data.pop("status", None)
    if status:
        if status not in {"active", "revoked"}:
            raise AppError("invalid_status", "Status must be active or revoked", 400)
        attendee.status = status
    if "email" in data:
        profile.email = str(data["email"]) if data["email"] else None
        profile.email_normalized = normalize_email(profile.email)
        data.pop("email")
    if "phone" in data:
        profile.phone = data["phone"]
        profile.phone_normalized = normalize_phone(data["phone"])
        data.pop("phone")
    for key, value in data.items():
        setattr(profile, key, value)
    write_audit(
        db,
        action="attendee.update",
        resource_type="attendee",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(attendee.id),
    )
    db.flush()
    return serialize_attendee(db, attendee)


def attendee_detail(db: Session, event: Event, attendee: Attendee) -> dict:
    payload = serialize_attendee(db, attendee)
    notes = list(
        db.scalars(
            select(AttendeeNote)
            .where(AttendeeNote.attendee_id == attendee.id)
            .order_by(AttendeeNote.created_at.desc())
        )
    )
    consents = list(db.scalars(select(AttendeeConsent).where(AttendeeConsent.attendee_id == attendee.id)))
    participations = list(
        db.scalars(select(RegistrationParticipant).where(RegistrationParticipant.attendee_id == attendee.id))
    )
    registrations = []
    for participant in participations:
        registration = db.get(Registration, participant.registration_id)
        if registration:
            registrations.append(
                {
                    "id": registration.id,
                    "registration_code": registration.registration_code,
                    "status": registration.status,
                    "role": participant.role,
                }
            )
    responses = list(
        db.scalars(
            select(FormResponse).where(
                FormResponse.participant_id.in_([item.id for item in participations] or [uuid.uuid4()])
            )
        )
    )
    payload.update(
        {
            "notes": [
                {"id": note.id, "body": note.body, "created_by": note.created_by, "created_at": note.created_at}
                for note in notes
            ],
            "consents": [
                {
                    "consent_type": item.consent_type,
                    "granted": item.granted,
                    "granted_at": item.granted_at,
                    "withdrawn_at": item.withdrawn_at,
                    "source": item.source,
                    "policy_version": item.policy_version,
                }
                for item in consents
            ],
            "registrations": registrations,
            "form_responses": [{"id": item.id, "answers": item.answers} for item in responses],
        }
    )
    return payload


def add_note(db: Session, event: Event, attendee: Attendee, body: str, actor: User) -> AttendeeNote:
    note = AttendeeNote(
        organization_id=event.organization_id,
        event_id=event.id,
        attendee_id=attendee.id,
        body=body,
        created_by=actor.id,
    )
    db.add(note)
    write_audit(
        db,
        action="attendee.note.create",
        resource_type="attendee",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(attendee.id),
    )
    db.flush()
    return note


def upsert_consent(db: Session, event: Event, attendee: Attendee, payload: ConsentUpdate, actor: User) -> AttendeeConsent:
    consent = db.scalar(
        select(AttendeeConsent).where(
            AttendeeConsent.attendee_id == attendee.id,
            AttendeeConsent.consent_type == payload.consent_type,
        )
    )
    now = utcnow()
    if consent is None:
        consent = AttendeeConsent(
            organization_id=event.organization_id,
            event_id=event.id,
            attendee_id=attendee.id,
            consent_type=payload.consent_type,
        )
        db.add(consent)
    consent.granted = payload.granted
    consent.source = payload.source
    consent.policy_version = payload.policy_version
    if payload.granted:
        consent.granted_at = now
        consent.withdrawn_at = None
    else:
        consent.withdrawn_at = now
    write_audit(
        db,
        action="attendee.consent.update",
        resource_type="attendee",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(attendee.id),
    )
    db.flush()
    return consent


def list_matches(db: Session, event: Event) -> list[dict]:
    rows = list(
        db.scalars(
            select(AttendeeMatchCandidate)
            .where(AttendeeMatchCandidate.event_id == event.id)
            .order_by(AttendeeMatchCandidate.created_at.desc())
        )
    )
    result = []
    for row in rows:
        left = db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == row.left_attendee_id))
        right = db.scalar(select(AttendeeProfile).where(AttendeeProfile.attendee_id == row.right_attendee_id))
        result.append(
            {
                "id": row.id,
                "left_attendee_id": row.left_attendee_id,
                "right_attendee_id": row.right_attendee_id,
                "signals": row.signals,
                "score": row.score,
                "status": row.status,
                "left_name": left.full_name if left else None,
                "right_name": right.full_name if right else None,
            }
        )
    return result


def merge_attendees(
    db: Session,
    event: Event,
    source_id: uuid.UUID,
    target_id: uuid.UUID,
    actor: User,
    reason: str | None = None,
) -> dict:
    if source_id == target_id:
        raise AppError("invalid_merge", "Cannot merge an attendee into itself", 400)
    source = get_attendee(db, event, source_id)
    target = get_attendee(db, event, target_id)
    if source.status == "merged" or target.status != "active":
        raise AppError("invalid_merge", "Merge requires an active target attendee", 400)
    source.status = "merged"
    source.merged_into_attendee_id = target.id
    target_registration_ids = {
        item.registration_id
        for item in db.scalars(
            select(RegistrationParticipant).where(RegistrationParticipant.attendee_id == target.id)
        )
    }
    for participant in list(
        db.scalars(select(RegistrationParticipant).where(RegistrationParticipant.attendee_id == source.id))
    ):
        if participant.registration_id in target_registration_ids:
            db.delete(participant)
        else:
            participant.attendee_id = target.id
    for registration in db.scalars(select(Registration).where(Registration.primary_attendee_id == source.id)):
        registration.primary_attendee_id = target.id
    photos = {
        item.attendee_id: item
        for item in db.scalars(
            select(AttendeePhoto).where(AttendeePhoto.attendee_id.in_((source.id, target.id)))
        )
    }
    if source.id in photos and target.id not in photos:
        photos[source.id].attendee_id = target.id
    for model in (Ticket, AttendeeCredential, CheckIn, PrintedBadge, AccessEntitlement):
        for item in db.scalars(select(model).where(model.attendee_id == source.id)):
            item.attendee_id = target.id
    # Face data is never moved between records; the attendee can opt in again.
    for profile in db.scalars(select(FaceProfile).where(FaceProfile.attendee_id == source.id)):
        db.delete(profile)
    for note in db.scalars(select(AttendeeNote).where(AttendeeNote.attendee_id == source.id)):
        note.attendee_id = target.id
    for consent in db.scalars(select(AttendeeConsent).where(AttendeeConsent.attendee_id == source.id)):
        existing = db.scalar(
            select(AttendeeConsent).where(
                AttendeeConsent.attendee_id == target.id,
                AttendeeConsent.consent_type == consent.consent_type,
            )
        )
        if existing:
            db.delete(consent)
        else:
            consent.attendee_id = target.id
    for match in db.scalars(
        select(AttendeeMatchCandidate).where(
            AttendeeMatchCandidate.event_id == event.id,
            AttendeeMatchCandidate.status == "pending",
        )
    ):
        if source.id in {match.left_attendee_id, match.right_attendee_id}:
            match.status = "reused"
    db.add(
        AttendeeMerge(
            organization_id=event.organization_id,
            event_id=event.id,
            source_attendee_id=source.id,
            target_attendee_id=target.id,
            merged_by=actor.id,
            reason=reason,
        )
    )
    write_audit(
        db,
        action="attendee.merge",
        resource_type="attendee",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(target.id),
        metadata={"source_attendee_id": str(source.id)},
    )
    db.flush()
    return serialize_attendee(db, target)


def decide_match(db: Session, event: Event, match_id: uuid.UUID, action: str, actor: User, reason: str | None) -> dict:
    match = db.get(AttendeeMatchCandidate, match_id)
    if match is None or match.event_id != event.id:
        raise NotFoundError("Match candidate not found")
    if action == "reuse":
        merge_attendees(db, event, match.right_attendee_id, match.left_attendee_id, actor, reason)
        match.status = "reused"
    elif action == "created_new":
        match.status = "created_new"
    elif action == "skipped":
        match.status = "skipped"
    else:
        raise AppError("invalid_action", "Action must be reuse, created_new, or skipped", 400)
    db.flush()
    return {"id": match.id, "status": match.status}


def export_attendees(db: Session, event: Event) -> list[dict]:
    return list_attendees(db, event)
