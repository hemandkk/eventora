from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.core.exceptions import NotFoundError
from app.models import Event, NotificationDelivery, Registration
from app.modules.notifications import service as notifications
from app.modules.rbac.service import require_event_permission
from app.modules.tickets import service
from app.modules.tickets.schemas import (
    ConfirmationTemplateWrite,
    TicketLayout,
    TicketTemplateWrite,
)

router = APIRouter(tags=["tickets"])
csrf = [Depends(require_csrf)]


def _event(auth: AuthContext, event_id: UUID, permission: str) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, permission)


def _registration(auth: AuthContext, event: Event, registration_id: UUID) -> Registration:
    registration = auth.db.get(Registration, registration_id)
    if registration is None or registration.event_id != event.id:
        raise NotFoundError("Registration not found")
    return registration


@router.get("/events/{event_id}/tickets")
def list_tickets(
    event_id: UUID,
    registration_id: UUID | None = None,
    auth: AuthContext = Depends(get_current_auth),
) -> list[dict]:
    return service.list_tickets(auth.db, _event(auth, event_id, "ticket.view"), registration_id)


@router.post("/events/{event_id}/registrations/{registration_id}/tickets", dependencies=csrf)
def generate_tickets(
    event_id: UUID, registration_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> list[dict]:
    event = _event(auth, event_id, "ticket.generate")
    registration = _registration(auth, event, registration_id)
    service.issue_tickets(auth.db, event, registration, auth.user)
    return service.list_tickets(auth.db, event, registration.id)


@router.post("/events/{event_id}/tickets/generate-missing", dependencies=csrf)
def generate_missing(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "ticket.generate")
    rows = auth.db.scalars(
        select(Registration).where(
            Registration.event_id == event.id, Registration.status == "confirmed"
        )
    )
    issued = sum(len(service.issue_tickets(auth.db, event, row, auth.user)) for row in list(rows))
    return {"issued": issued}


@router.post("/events/{event_id}/tickets/{ticket_id}/reissue", dependencies=csrf)
def reissue(event_id: UUID, ticket_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "ticket.reissue")
    ticket = service.get_ticket(auth.db, event, ticket_id)
    return service.reissue_ticket(auth.db, event, ticket, auth.user)


@router.post("/events/{event_id}/tickets/{ticket_id}/revoke", dependencies=csrf)
def revoke(event_id: UUID, ticket_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "ticket.reissue")
    ticket = service.get_ticket(auth.db, event, ticket_id)
    service.revoke_ticket(auth.db, event, ticket, auth.user)
    return service.serialize_ticket(auth.db, ticket)


@router.get("/events/{event_id}/tickets/{ticket_id}/download")
def download(
    event_id: UUID,
    ticket_id: UUID,
    format: str = "pdf",
    auth: AuthContext = Depends(get_current_auth),
) -> Response:
    event = _event(auth, event_id, "ticket.view")
    ticket = service.get_ticket(auth.db, event, ticket_id)
    fmt = "png" if format == "png" else "pdf"
    return Response(
        service.ticket_file(auth.db, event, ticket, fmt),
        media_type="image/png" if fmt == "png" else "application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{ticket.ticket_code}.{fmt}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/events/{event_id}/ticket-templates")
def list_templates(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    return service.list_templates(auth.db, _event(auth, event_id, "ticket.view"))


@router.post("/events/{event_id}/ticket-templates", dependencies=csrf)
def create_template(
    event_id: UUID, payload: TicketTemplateWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "ticket.design")
    return service.save_template(auth.db, event, payload, auth.user)


@router.post("/events/{event_id}/ticket-templates/preview", dependencies=csrf)
def preview_template(
    event_id: UUID, layout: TicketLayout, auth: AuthContext = Depends(get_current_auth)
) -> Response:
    event = _event(auth, event_id, "ticket.design")
    return Response(service.preview_template(event, layout), media_type="image/png")


@router.put("/events/{event_id}/ticket-templates/{template_id}", dependencies=csrf)
def update_template(
    event_id: UUID,
    template_id: UUID,
    payload: TicketTemplateWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "ticket.design")
    return service.save_template(auth.db, event, payload, auth.user, template_id)


@router.get("/events/{event_id}/confirmation-template")
def get_confirmation(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    return service.current_confirmation(auth.db, _event(auth, event_id, "ticket.view"))


@router.put("/events/{event_id}/confirmation-template", dependencies=csrf)
def put_confirmation(
    event_id: UUID,
    payload: ConfirmationTemplateWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "ticket.design")
    return service.save_confirmation(auth.db, event, payload, auth.user)


@router.post("/events/{event_id}/confirmation-template/preview", dependencies=csrf)
def preview_confirmation(
    event_id: UUID,
    payload: ConfirmationTemplateWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> Response:
    event = _event(auth, event_id, "ticket.design")
    return Response(service.preview_confirmation(event, payload), media_type="image/png")


@router.get("/events/{event_id}/notifications")
def list_notifications(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = _event(auth, event_id, "registration.view")
    rows = auth.db.scalars(
        select(NotificationDelivery)
        .where(NotificationDelivery.event_id == event.id)
        .order_by(NotificationDelivery.created_at.desc())
        .limit(200)
    )
    return [
        {
            key: getattr(row, key)
            for key in (
                "id", "registration_id", "kind", "recipient", "subject",
                "status", "attempts", "last_error", "sent_at", "created_at",
            )
        }
        for row in rows
    ]


@router.post("/events/{event_id}/notifications/{delivery_id}/retry", dependencies=csrf)
def retry_notification(
    event_id: UUID, delivery_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "registration.update")
    delivery = auth.db.get(NotificationDelivery, delivery_id)
    if delivery is None or delivery.event_id != event.id:
        raise NotFoundError("Notification not found")
    notifications.deliver(auth.db, delivery)
    return {"status": delivery.status}
