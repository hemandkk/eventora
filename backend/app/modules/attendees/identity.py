import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Attendee, AttendeeMatchCandidate, AttendeeProfile, Event, ExternalIdentity

NAME_RE = re.compile(r"\s+")


def normalize_email(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip().lower()
    return cleaned or None


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D+", "", value)
    return digits or None


def normalize_name(value: str | None) -> str:
    return NAME_RE.sub(" ", (value or "").strip().lower())


def next_code(db: Session, event_id: uuid.UUID, prefix: str, model, field) -> str:
    codes = list(db.scalars(select(field).where(model.event_id == event_id)))
    highest = 0
    for code in codes:
        try:
            highest = max(highest, int(str(code).rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return f"{prefix}-{highest + 1:06d}"


def bind_external_identity(
    db: Session,
    event: Event,
    attendee: Attendee,
    source: str | None,
    external_id: str | None,
) -> None:
    if not source or not external_id:
        return
    existing = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.event_id == event.id,
            ExternalIdentity.source == source,
            ExternalIdentity.entity_type == "attendee",
            ExternalIdentity.external_id == external_id,
        )
    )
    if existing:
        return
    db.add(
        ExternalIdentity(
            organization_id=event.organization_id,
            event_id=event.id,
            entity_type="attendee",
            entity_id=attendee.id,
            source=source,
            external_id=external_id,
        )
    )
    db.flush()


def find_external_attendee(
    db: Session, event_id: uuid.UUID, source: str | None, external_id: str | None
) -> Attendee | None:
    if not source or not external_id:
        return None
    identity = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.event_id == event_id,
            ExternalIdentity.source == source,
            ExternalIdentity.entity_type == "attendee",
            ExternalIdentity.external_id == external_id,
        )
    )
    if identity is None:
        return None
    return db.get(Attendee, identity.entity_id)


def match_attendee(
    db: Session,
    event: Event,
    *,
    full_name: str,
    email: str | None,
    phone: str | None,
    source: str | None = None,
    external_attendee_id: str | None = None,
) -> tuple[Attendee | None, list[tuple[Attendee, dict, int]]]:
    external = find_external_attendee(db, event.id, source, external_attendee_id)
    if external and external.status == "active":
        return external, []

    email_n = normalize_email(email)
    phone_n = normalize_phone(phone)
    name_n = normalize_name(full_name)
    profiles = list(
        db.scalars(
            select(AttendeeProfile).where(
                AttendeeProfile.event_id == event.id,
            )
        )
    )
    reuse: Attendee | None = None
    uncertain: list[tuple[Attendee, dict, int]] = []
    for profile in profiles:
        attendee = db.get(Attendee, profile.attendee_id)
        if attendee is None or attendee.status != "active":
            continue
        signals: dict[str, bool] = {}
        score = 0
        if email_n and profile.email_normalized == email_n:
            signals["email"] = True
            score += 50
        if phone_n and profile.phone_normalized == phone_n:
            signals["phone"] = True
            score += 40
        if name_n and normalize_name(profile.full_name) == name_n:
            signals["name"] = True
            score += 10
        if not signals.get("email") and not signals.get("phone"):
            continue
        if signals.get("name") and (signals.get("email") or signals.get("phone")):
            reuse = attendee
            break
        uncertain.append((attendee, signals, score))
    return reuse, uncertain


def record_uncertain_matches(
    db: Session,
    event: Event,
    attendee: Attendee,
    matches: list[tuple[Attendee, dict, int]],
) -> None:
    for other, signals, score in matches:
        left, right = sorted([attendee.id, other.id], key=str)
        existing = db.scalar(
            select(AttendeeMatchCandidate).where(
                AttendeeMatchCandidate.event_id == event.id,
                AttendeeMatchCandidate.left_attendee_id == left,
                AttendeeMatchCandidate.right_attendee_id == right,
                AttendeeMatchCandidate.status == "pending",
            )
        )
        if existing:
            continue
        db.add(
            AttendeeMatchCandidate(
                organization_id=event.organization_id,
                event_id=event.id,
                left_attendee_id=left,
                right_attendee_id=right,
                signals=signals,
                score=score,
                status="pending",
            )
        )
    db.flush()
