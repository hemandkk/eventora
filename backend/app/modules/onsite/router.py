from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Response, UploadFile

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.models import Event
from app.modules.onsite import service
from app.modules.onsite.schemas import (
    BadgePrint,
    BadgeWrite,
    CounterPayment,
    ScanRequest,
    SpotRequest,
    UndoCheckIn,
)
from app.modules.rbac.service import require_event_permission, user_event_permissions
from app.modules.tickets.schemas import TicketLayout

router = APIRouter(prefix="/events/{event_id}", tags=["onsite"])
csrf = [Depends(require_csrf)]
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def _event(auth: AuthContext, event_id: UUID, permission: str) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, permission)


def _can(auth: AuthContext, event: Event, permission: str) -> bool:
    return permission in user_event_permissions(
        auth.db, auth.user_id, event.organization_id, event.id
    )


@router.get("/onsite/options")
def options(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "registration.spot")
    return service.options(auth.db, event) | {
        "can_collect": _can(auth, event, "payment.collect")
    }


@router.get("/onsite/lookup")
def lookup(event_id: UUID, q: str = "", auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "access.scan")
    return {
        "registrations": service.lookup(auth.db, event, q),
        "permissions": {
            "collect": _can(auth, event, "payment.collect"),
            "print": _can(auth, event, "badge.print"),
            "undo": _can(auth, event, "access.undo"),
            "photo": _can(auth, event, "registration.spot"),
        },
    }


@router.post("/onsite/registrations", dependencies=csrf)
def spot_register(
    event_id: UUID,
    payload: SpotRequest,
    auth: AuthContext = Depends(get_current_auth),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    event = _event(auth, event_id, "registration.spot")
    if payload.payment:
        _event(auth, event_id, "payment.collect")
    return service.spot_register(auth.db, event, payload, auth.user, idempotency_key)


@router.post("/onsite/registrations/{registration_id}/payments", dependencies=csrf)
def collect_payment(
    event_id: UUID,
    registration_id: UUID,
    payload: CounterPayment,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "payment.collect")
    return service.collect_payment(auth.db, event, registration_id, payload, auth.user)


@router.post("/check-ins/scan", dependencies=csrf)
def scan(
    event_id: UUID, payload: ScanRequest, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.scan")
    return service.scan(
        auth.db,
        event,
        payload.code,
        payload.station,
        payload.idempotency_key,
        staff_user_id=auth.user_id,
    )


@router.post("/check-ins/{check_in_id}/undo", dependencies=csrf)
def undo(
    event_id: UUID,
    check_in_id: UUID,
    payload: UndoCheckIn,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.undo")
    return service.undo_check_in(auth.db, event, check_in_id, payload.reason, auth.user)


@router.get("/check-ins/dashboard")
def dashboard(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "access.report")
    return service.dashboard(auth.db, event, include_money=_can(auth, event, "payment.view"))


@router.put("/onsite/attendees/{attendee_id}/photo", dependencies=csrf)
async def upload_photo(
    event_id: UUID,
    attendee_id: UUID,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "registration.spot")
    data = await file.read(service.MAX_PHOTO_BYTES + 1)
    service.save_photo(auth.db, event, attendee_id, data, auth.user)
    return {"status": "saved"}


@router.get("/onsite/attendees/{attendee_id}/photo")
def photo(
    event_id: UUID, attendee_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> Response:
    event = _event(auth, event_id, "access.scan")
    data = service.get_photo(auth.db, event, attendee_id)
    return Response(data, media_type="image/jpeg", headers=PRIVATE)


@router.get("/badge-template")
def get_badge(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    return service.badge_template(auth.db, _event(auth, event_id, "badge.design"))


@router.put("/badge-template", dependencies=csrf)
def put_badge(
    event_id: UUID, payload: BadgeWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "badge.design")
    return service.save_badge_template(auth.db, event, payload.layout, auth.user)


@router.post("/badge-template/preview", dependencies=csrf)
def preview_badge(
    event_id: UUID, layout: TicketLayout, auth: AuthContext = Depends(get_current_auth)
) -> Response:
    event = _event(auth, event_id, "badge.design")
    return Response(service.preview_badge(event, layout), media_type="image/png")


@router.post("/badges/print", dependencies=csrf)
def print_badges(
    event_id: UUID, payload: BadgePrint, auth: AuthContext = Depends(get_current_auth)
) -> Response:
    event = _event(auth, event_id, "badge.print")
    data = service.print_badges(auth.db, event, payload.ticket_ids, auth.user)
    return Response(data, media_type="application/pdf", headers=PRIVATE)
