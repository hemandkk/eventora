"""Delivery log with an after-commit outbox, so mail is never sent for rolled-back work."""

import logging
import uuid

from sqlalchemy import event as sa_event
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.rls import set_rls_bypass
from app.core.security import derive_token, utcnow
from app.integrations.email.service import send_email
from app.models import AttendeeProfile, Event, NotificationDelivery, Registration
from app.modules.tickets import render
from app.modules.tickets.service import current_confirmation

logger = logging.getLogger("eventora.notifications")
OUTBOX = "notification_outbox"


def registration_link(event: Event, registration: Registration) -> str:
    token = derive_token("registration", registration.id)
    base = get_settings().frontend_url.rstrip("/")
    # The token sits in the fragment, which browsers never send to a server.
    return f"{base}/e/{event.slug}/registration/{registration.id}#token={token}"


def queue_confirmation(db: Session, event: Event, registration: Registration) -> None:
    profile = db.scalar(
        select(AttendeeProfile).where(
            AttendeeProfile.attendee_id == registration.primary_attendee_id
        )
    )
    if profile is None or not profile.email:
        return
    template = current_confirmation(db, event)
    context = {
        "attendee_name": profile.full_name,
        "event_name": event.title,
        "registration_id": registration.registration_code,
    }
    link = registration_link(event, registration)
    delivery = NotificationDelivery(
        organization_id=event.organization_id,
        event_id=event.id,
        registration_id=registration.id,
        kind="confirmation",
        recipient=profile.email,
        subject=render.fill(template["subject"], context)[:240],
        body=f"{render.fill(template['body'], context)}\n\nTickets and confirmation: {link}",
        status="queued",
    )
    db.add(delivery)
    db.flush()
    db.info.setdefault(OUTBOX, []).append(delivery.id)


def deliver(db: Session, delivery: NotificationDelivery) -> None:
    delivery.attempts += 1
    try:
        delivery.status = send_email(
            to_email=delivery.recipient, subject=delivery.subject, body=delivery.body
        )
        delivery.sent_at = utcnow()
        delivery.last_error = None
    except OSError as exc:  # smtplib errors are OSError subclasses
        delivery.status = "failed"
        delivery.last_error = type(exc).__name__
        logger.warning("email delivery failed: %s", type(exc).__name__)


def _dispatch(ids: list[uuid.UUID]) -> None:
    db = SessionLocal()
    try:
        set_rls_bypass(db, True)
        for delivery_id in ids:
            delivery = db.get(NotificationDelivery, delivery_id)
            if delivery and delivery.status == "queued":
                deliver(db, delivery)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("notification dispatch failed")
    finally:
        db.close()


@sa_event.listens_for(SessionLocal, "after_commit")
def _after_commit(session: Session) -> None:
    ids = session.info.pop(OUTBOX, None)
    if ids:
        _dispatch(ids)


@sa_event.listens_for(SessionLocal, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(OUTBOX, None)
