"""Certificates and feedback."""

import secrets
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import utcnow
from app.models import (
    AttendeeProfile,
    Certificate,
    CertificateSettings,
    CheckIn,
    Event,
    FeedbackForm,
    FeedbackResponse,
    ProgramSession,
    Registration,
    RegistrationParticipant,
    Ticket,
    User,
)
from app.modules.program.common import audit, owned, tenant
from app.modules.program.schemas import CertificateWrite, FeedbackWrite
from app.modules.tickets import render

DEFAULT_CERTIFICATE = {
    "title": "Certificate of Attendance",
    "body": "This certifies that {{name}} attended {{event}} on {{date}}.",
    "signatory": None,
    "requirement": "checked_in",
    "released": False,
}


# Certificates


def certificate_settings(db: Session, event: Event) -> dict:
    row = db.scalar(select(CertificateSettings).where(CertificateSettings.event_id == event.id))
    if row is None:
        return dict(DEFAULT_CERTIFICATE)
    return {key: getattr(row, key) for key in DEFAULT_CERTIFICATE}


def save_certificate_settings(
    db: Session, event: Event, payload: CertificateWrite, actor: User
) -> dict:
    row = db.scalar(select(CertificateSettings).where(CertificateSettings.event_id == event.id))
    if row is None:
        row = CertificateSettings(**tenant(event))
        db.add(row)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.flush()
    audit(db, event, actor, "certificate.settings", "certificate_settings", row.id,
          released=row.released)
    return certificate_settings(db, event)


def issued_count(db: Session, event: Event) -> int:
    return db.scalar(select(func.count()).where(Certificate.event_id == event.id))


def certificate_ineligibility(
    db: Session, config: dict, registration: Registration, participant_id: uuid.UUID
) -> str | None:
    if not config["released"]:
        return "Certificates have not been released yet"
    if registration.status != "confirmed":
        return "The registration is not confirmed"
    ticket = db.scalar(
        select(Ticket.id).where(
            Ticket.participant_id == participant_id, Ticket.status == "active"
        )
    )
    if ticket is None:
        return "There is no active ticket"
    if config["requirement"] == "checked_in":
        attended = db.scalar(
            select(CheckIn.id).where(
                CheckIn.participant_id == participant_id, CheckIn.undone_at.is_(None)
            )
        )
        if not attended:
            return "Certificates are for people who checked in"
    return None


def _render(config: dict, context: dict, serial: str) -> bytes:
    """A4 landscape at 150 DPI."""
    from PIL import Image, ImageDraw

    width, height = 1754, 1240
    page = Image.new("RGB", (width, height), "#fffdf8")
    draw = ImageDraw.Draw(page)
    draw.rectangle((40, 40, width - 40, height - 40), outline="#0f766e", width=8)
    box = (160, width - 320)

    def line(y: int, text: str, size: int, color: str, max_height: int) -> None:
        render._text(draw, (box[0], y, box[1], max_height), text, size, color, "center")

    line(150, context["event"], 34, "#0f766e", 100)
    line(280, config["title"], 72, "#111827", 200)
    line(500, context["name"], 64, "#0f766e", 180)
    line(710, render.fill(config["body"], context), 32, "#374151", 260)
    if config["signatory"]:
        draw.line((width / 2 - 220, 1020, width / 2 + 220, 1020), fill="#9ca3af", width=2)
        line(1035, config["signatory"], 28, "#111827", 80)
    line(1140, f"Verification code {serial}", 22, "#6b7280", 40)
    return render.to_bytes([page], "pdf")


def certificate_pdf(
    db: Session, event: Event, registration: Registration, participant_id: uuid.UUID
) -> tuple[bytes, str]:
    participant = db.get(RegistrationParticipant, participant_id)
    if participant is None or participant.registration_id != registration.id:
        raise NotFoundError("Participant not found")
    config = certificate_settings(db, event)
    reason = certificate_ineligibility(db, config, registration, participant.id)
    if reason:
        raise ConflictError(reason)
    # Serialise first-time issue for this person.
    db.execute(
        select(RegistrationParticipant.id)
        .where(RegistrationParticipant.id == participant.id)
        .with_for_update()
    )
    record = db.scalar(select(Certificate).where(Certificate.participant_id == participant.id))
    if record is None:
        name = db.scalar(
            select(AttendeeProfile.full_name).where(
                AttendeeProfile.attendee_id == participant.attendee_id
            )
        )
        record = Certificate(
            **tenant(event),
            participant_id=participant.id,
            serial=secrets.token_hex(8).upper(),
            holder_name=name,
        )
        db.add(record)
        db.flush()
    day = (event.starts_at or utcnow()).strftime("%d %B %Y")
    context = {"name": record.holder_name, "event": event.title, "date": day}
    return _render(config, context, record.serial), record.serial


def verify(db: Session, serial: str) -> dict:
    record = db.scalar(select(Certificate).where(Certificate.serial == serial.strip().upper()))
    if record is None:
        raise NotFoundError("No certificate has this code")
    event = db.get(Event, record.event_id)
    return {
        "name": record.holder_name,
        "event": event.title,
        "starts_at": event.starts_at,
        "issued_at": record.created_at,
    }


# Feedback


def _summary(db: Session, form: FeedbackForm) -> dict:
    answers = list(
        db.scalars(
            select(FeedbackResponse.answers)
            .where(FeedbackResponse.form_id == form.id)
            .order_by(FeedbackResponse.created_at.desc())
        )
    )
    results = []
    for question in form.questions:
        given = [item[question["id"]] for item in answers if question["id"] in item]
        entry = {"id": question["id"], "label": question["label"], "type": question["type"],
                 "answered": len(given)}
        if question["type"] == "rating":
            entry["average"] = round(sum(given) / len(given), 2) if given else None
        elif question["type"] == "choice":
            entry["counts"] = {option: given.count(option) for option in question["options"]}
        else:
            entry["comments"] = given[:100]
        results.append(entry)
    return {"responses": len(answers), "results": results}


def form_out(row: FeedbackForm) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "session_id": row.session_id,
        "questions": row.questions,
        "status": row.status,
    }


def list_forms(db: Session, event: Event) -> list[dict]:
    rows = db.scalars(
        select(FeedbackForm)
        .where(FeedbackForm.event_id == event.id)
        .order_by(FeedbackForm.created_at)
    )
    return [form_out(row) | _summary(db, row) for row in rows]


def save_form(
    db: Session, event: Event, payload: FeedbackWrite, actor: User, form_id: uuid.UUID | None = None
) -> dict:
    row = (
        owned(db, event, FeedbackForm, form_id, "Form") if form_id else FeedbackForm(**tenant(event))
    )
    if payload.session_id:
        owned(db, event, ProgramSession, payload.session_id, "Session")
    questions = [item.model_dump() for item in payload.questions]
    if form_id and questions != row.questions:
        answered = db.scalar(select(func.count()).where(FeedbackResponse.form_id == row.id))
        if answered:
            raise ConflictError("Questions cannot change once people have answered")
    row.title = payload.title
    row.session_id = payload.session_id
    row.questions = questions
    row.status = payload.status
    db.add(row)
    db.flush()
    audit(db, event, actor, "feedback.save", "feedback_form", row.id, status=row.status)
    return form_out(row) | _summary(db, row)


def delete_form(db: Session, event: Event, form_id: uuid.UUID, actor: User) -> None:
    row = owned(db, event, FeedbackForm, form_id, "Form")
    audit(db, event, actor, "feedback.delete", "feedback_form", row.id)
    db.delete(row)
    db.flush()


def _validate(questions: list[dict], answers: dict) -> dict:
    known = {item["id"] for item in questions}
    if set(answers) - known:
        raise AppError("invalid_answer", "Unknown question", 400)
    clean = {}
    for question in questions:
        value = answers.get(question["id"])
        if isinstance(value, str):
            value = value.strip()
        if value in (None, ""):
            if question["required"]:
                raise AppError("answer_required", f"Please answer: {question['label']}", 400)
            continue
        kind = question["type"]
        valid = (
            (kind == "rating" and isinstance(value, int) and 1 <= value <= 5)
            or (kind == "choice" and value in question["options"])
            or (kind == "text" and isinstance(value, str) and len(value) <= 2000)
        )
        if not valid:
            raise AppError("invalid_answer", f"Invalid answer: {question['label']}", 400)
        clean[question["id"]] = value
    if not clean:
        raise AppError("answer_required", "Answer at least one question", 400)
    return clean


def submit(
    db: Session,
    event: Event,
    registration: Registration,
    form_id: uuid.UUID,
    participant_id: uuid.UUID,
    answers: dict,
) -> None:
    form = owned(db, event, FeedbackForm, form_id, "Form")
    if form.status != "open":
        raise ConflictError("This form is closed")
    participant = db.get(RegistrationParticipant, participant_id)
    if participant is None or participant.registration_id != registration.id:
        raise NotFoundError("Participant not found")
    if registration.status != "confirmed":
        raise ConflictError("Feedback is open to confirmed registrations")
    clean = _validate(form.questions, answers)
    db.execute(
        select(RegistrationParticipant.id)
        .where(RegistrationParticipant.id == participant.id)
        .with_for_update()
    )
    row = db.scalar(
        select(FeedbackResponse).where(
            FeedbackResponse.form_id == form.id,
            FeedbackResponse.participant_id == participant.id,
        )
    )
    if row is None:
        row = FeedbackResponse(**tenant(event), form_id=form.id, participant_id=participant.id)
        db.add(row)
    row.answers = clean
    db.flush()
