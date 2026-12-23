"""The only place a registration becomes confirmed or cancelled."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import utcnow
from app.models import (
    Event,
    Payment,
    Registration,
    RegistrationPackage,
    RegistrationParticipant,
    RegistrationStatusHistory,
    Ticket,
    User,
)
from app.modules.notifications.service import queue_confirmation
from app.modules.tickets.service import issue_tickets, revoke_ticket


def set_status(
    db: Session,
    event: Event,
    registration: Registration,
    status: str,
    actor: User | None,
    note: str | None = None,
) -> None:
    previous = registration.status
    registration.status = status
    db.add(
        RegistrationStatusHistory(
            organization_id=event.organization_id,
            event_id=event.id,
            registration_id=registration.id,
            from_status=previous if previous != status else None,
            to_status=status,
            changed_by=actor.id if actor else None,
            note=note,
            created_at=utcnow(),
        )
    )
    db.flush()


def party_size(db: Session, registration: Registration) -> int:
    return db.scalar(
        select(func.count())
        .select_from(RegistrationParticipant)
        .where(RegistrationParticipant.registration_id == registration.id)
    )


def locked_package(db: Session, registration: Registration) -> RegistrationPackage:
    return db.scalar(
        select(RegistrationPackage)
        .where(RegistrationPackage.id == registration.package_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def has_capacity(package: RegistrationPackage, seats: int) -> bool:
    return package.quantity is None or package.sold_count + seats <= package.quantity


def confirm(
    db: Session,
    event: Event,
    registration: Registration,
    actor: User | None,
    *,
    notify: bool = True,
    note: str | None = None,
) -> None:
    if registration.status == "confirmed":
        issue_tickets(db, event, registration, actor)
        return
    package = locked_package(db, registration)
    seats = party_size(db, registration)
    if not has_capacity(package, seats):
        raise AppError("sold_out", "This package is sold out", 409)
    package.sold_count += seats
    set_status(db, event, registration, "confirmed", actor, note)
    issue_tickets(db, event, registration, actor)
    if notify:
        queue_confirmation(db, event, registration)


def cancel(
    db: Session,
    event: Event,
    registration: Registration,
    actor: User | None,
    note: str | None = None,
) -> None:
    if registration.status == "cancelled":
        return
    if registration.status == "confirmed":
        package = locked_package(db, registration)
        package.sold_count = max(package.sold_count - party_size(db, registration), 0)
    for ticket in db.scalars(
        select(Ticket).where(Ticket.registration_id == registration.id, Ticket.status == "active")
    ):
        revoke_ticket(db, event, ticket, actor)
    for payment in db.scalars(
        select(Payment).where(
            Payment.registration_id == registration.id, Payment.status.in_(("initiated", "pending"))
        )
    ):
        payment.status = "cancelled"
    set_status(db, event, registration, "cancelled", actor, note)
