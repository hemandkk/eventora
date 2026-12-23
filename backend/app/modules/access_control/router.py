from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_client_ip, get_current_auth, require_csrf
from app.core.exceptions import AppError, NotFoundError
from app.core.redis import get_redis
from app.models import AccessScan, Event
from app.modules.access_control import devices, service
from app.modules.access_control.schemas import (
    AccessScanRequest,
    CardAssign,
    CounterWrite,
    DeviceCreate,
    OverrideWrite,
    PairRequest,
    PointWrite,
    Reverse,
    StaffUnverifiedBatch,
    UnverifiedBatch,
)
from app.modules.onsite import service as onsite
from app.modules.rbac.service import require_event_permission, user_event_permissions

router = APIRouter(prefix="/events/{event_id}", tags=["access"])
scanner_router = APIRouter(prefix="/scanner", tags=["scanner"])
csrf = [Depends(require_csrf)]
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
PAIR_ATTEMPTS_PER_MINUTE = 10


def _event(auth: AuthContext, event_id: UUID, permission: str) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, permission)


def _permissions(auth: AuthContext, event: Event) -> set[str]:
    return set(user_event_permissions(auth.db, auth.user_id, event.organization_id, event.id))


@router.get("/access-points")
def points(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "access.scan")
    return {
        "access_points": service.list_points(auth.db, event),
        "can_configure": "access.configure" in _permissions(auth, event),
    }


@router.post("/access-points", dependencies=csrf)
def create_point(
    event_id: UUID, payload: PointWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return service.save_point(auth.db, event, payload, auth.user)


@router.put("/access-points/{point_id}", dependencies=csrf)
def update_point(
    event_id: UUID,
    point_id: UUID,
    payload: PointWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return service.save_point(auth.db, event, payload, auth.user, point_id)


@router.post("/access-points/{point_id}/counters", dependencies=csrf)
def create_counter(
    event_id: UUID,
    point_id: UUID,
    payload: CounterWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return service.save_counter(auth.db, event, point_id, payload, auth.user)


@router.put("/access-points/{point_id}/counters/{counter_id}", dependencies=csrf)
def update_counter(
    event_id: UUID,
    point_id: UUID,
    counter_id: UUID,
    payload: CounterWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return service.save_counter(auth.db, event, point_id, payload, auth.user, counter_id)


@router.put("/access-points/{point_id}/overrides", dependencies=csrf)
def override(
    event_id: UUID,
    point_id: UUID,
    payload: OverrideWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return service.set_override(auth.db, event, point_id, payload, auth.user)


@router.post("/access-points/{point_id}/scan", dependencies=csrf)
def scan(
    event_id: UUID,
    point_id: UUID,
    payload: AccessScanRequest,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.scan")
    return service.scan(
        auth.db,
        event,
        point_id,
        payload.code,
        payload.idempotency_key,
        staff_user_id=auth.user_id,
        counter_id=payload.counter_id,
    )


@router.post("/access-scans/unverified", dependencies=csrf)
def unverified(
    event_id: UUID, payload: StaffUnverifiedBatch, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.scan")
    return {
        "results": service.log_unverified(
            auth.db,
            event,
            payload.items,
            staff_user_id=auth.user_id,
            station=payload.station,
            point_id=payload.access_point_id,
            counter_id=payload.counter_id,
        )
    }


@router.post("/access-scans/{scan_id}/reverse", dependencies=csrf)
def reverse(
    event_id: UUID,
    scan_id: UUID,
    payload: Reverse,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "access.undo")
    return service.reverse(auth.db, event, scan_id, payload.reason, auth.user)


@router.get("/access-live")
def live(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "access.report")
    return {
        "access_points": service.live(auth.db, event),
        "can_reverse": "access.undo" in _permissions(auth, event),
    }


@router.put("/tickets/{ticket_id}/card", dependencies=csrf)
def assign_card(
    event_id: UUID,
    ticket_id: UUID,
    payload: CardAssign,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "registration.spot")
    service.assign_card(auth.db, event, ticket_id, payload.uid, auth.user)
    return {"status": "linked"}


@router.get("/scanners")
def list_scanners(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    return devices.list_devices(auth.db, _event(auth, event_id, "access.configure"))


@router.post("/scanners", dependencies=csrf)
def create_scanner(
    event_id: UUID, payload: DeviceCreate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return devices.create_device(auth.db, event, payload, auth.user)


@router.post("/scanners/{device_id}/code", dependencies=csrf)
def renew_scanner(
    event_id: UUID, device_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return devices.renew_code(auth.db, event, device_id, auth.user)


@router.post("/scanners/{device_id}/revoke", dependencies=csrf)
def revoke_scanner(
    event_id: UUID, device_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "access.configure")
    return devices.revoke(auth.db, event, device_id, auth.user)


# Runtime used by enrolled scanners. These take a bearer token, never an admin cookie.


@scanner_router.post("/pair")
def pair(payload: PairRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    key = f"scanner-pair:{get_client_ip(request)}"
    attempts = get_redis().incr(key)
    if attempts == 1:
        get_redis().expire(key, 60)
    if attempts > PAIR_ATTEMPTS_PER_MINUTE:
        raise AppError("too_many_attempts", "Too many attempts. Wait a minute.", 429)
    return devices.pair(db, payload.code)


@scanner_router.get("/me")
def me(db: Session = Depends(get_db), authorization: str | None = Header(default=None)) -> dict:
    return devices.profile(db, devices.authenticate(db, authorization))


@scanner_router.post("/scan")
def device_scan(
    payload: AccessScanRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> dict:
    device = devices.authenticate(db, authorization)
    event = db.get(Event, device.event_id)
    if device.access_point_id:
        return service.scan(
            db,
            event,
            device.access_point_id,
            payload.code,
            payload.idempotency_key,
            staff_user_id=device.enrolled_by,
            counter_id=device.counter_id,
            device_id=device.id,
        )
    return onsite.scan(
        db,
        event,
        payload.code,
        device.name,
        payload.idempotency_key,
        staff_user_id=device.enrolled_by,
        device_id=device.id,
    )


@scanner_router.post("/unverified")
def device_unverified(
    payload: UnverifiedBatch,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> dict:
    device = devices.authenticate(db, authorization)
    return {
        "results": service.log_unverified(
            db,
            db.get(Event, device.event_id),
            payload.items,
            staff_user_id=device.enrolled_by,
            station=device.name,
            point_id=device.access_point_id,
            counter_id=device.counter_id,
            device_id=device.id,
        )
    }


@scanner_router.get("/attendees/{attendee_id}/photo")
def device_photo(
    attendee_id: UUID,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> Response:
    device = devices.authenticate(db, authorization)
    # A scanner may only see photos of people it has scanned.
    seen = db.scalar(
        select(AccessScan.id).where(
            AccessScan.device_id == device.id, AccessScan.attendee_id == attendee_id
        )
    )
    if not seen:
        raise NotFoundError("No photo for this attendee")
    data = onsite.get_photo(db, db.get(Event, device.event_id), attendee_id)
    return Response(data, media_type="image/jpeg", headers=PRIVATE)
