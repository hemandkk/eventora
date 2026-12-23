from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_client_ip, get_current_auth, require_csrf
from app.core.exceptions import AppError
from app.core.redis import get_redis
from app.modules.rbac.service import require_event_permission
from app.modules.registrations import service
from app.modules.registrations.schemas import (
    FormDraftUpdate,
    FormPublic,
    PackageCreate,
    PackagePublic,
    PackageUpdate,
    RegistrationCreate,
    RegistrationPublic,
    RegistrationStatusUpdate,
)

router = APIRouter(tags=["registrations"])


@router.get("/events/{event_id}/packages", response_model=list[PackagePublic])
def list_packages(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "package.view")
    return service.list_packages(auth.db, event)


@router.post("/events/{event_id}/packages", response_model=PackagePublic, dependencies=[Depends(require_csrf)])
def create_package(event_id: UUID, payload: PackageCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "package.manage")
    return service.create_package(auth.db, event, payload, auth.user)


@router.patch(
    "/events/{event_id}/packages/{package_id}",
    response_model=PackagePublic,
    dependencies=[Depends(require_csrf)],
)
def update_package(
    event_id: UUID, package_id: UUID, payload: PackageUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "package.manage")
    return service.update_package(auth.db, event, package_id, payload, auth.user)


@router.get("/events/{event_id}/forms", response_model=FormPublic)
def get_form(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "form.view")
    return service.get_form(auth.db, event)


@router.put("/events/{event_id}/forms", response_model=FormPublic, dependencies=[Depends(require_csrf)])
def save_form(event_id: UUID, payload: FormDraftUpdate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "form.manage")
    return service.save_form_draft(auth.db, event, payload, auth.user)


@router.post("/events/{event_id}/forms/publish", response_model=FormPublic, dependencies=[Depends(require_csrf)])
def publish_form(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "form.manage")
    return service.publish_form(auth.db, event, auth.user)


@router.get("/events/{event_id}/registration-dashboard")
def registration_dashboard(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "registration.view")
    return service.event_registration_dashboard(auth.db, event)


@router.get("/events/{event_id}/registrations", response_model=list[RegistrationPublic])
def list_registrations(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "registration.view")
    return service.list_registrations(auth.db, event)


@router.post(
    "/events/{event_id}/registrations",
    response_model=RegistrationPublic,
    dependencies=[Depends(require_csrf)],
)
def create_admin_registration(
    event_id: UUID,
    payload: RegistrationCreate,
    auth: AuthContext = Depends(get_current_auth),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "registration.create")
    if payload.registration_type == "online":
        payload.registration_type = "admin"
    return service.create_registration(
        auth.db, event, payload, actor=auth.user, public=False, idempotency_key=idempotency_key
    )


@router.get("/events/{event_id}/registrations/{registration_id}", response_model=RegistrationPublic)
def get_registration(
    event_id: UUID, registration_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "registration.view")
    return service.get_registration(auth.db, event, registration_id)


@router.patch(
    "/events/{event_id}/registrations/{registration_id}",
    response_model=RegistrationPublic,
    dependencies=[Depends(require_csrf)],
)
def update_registration(
    event_id: UUID,
    registration_id: UUID,
    payload: RegistrationStatusUpdate,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "registration.update")
    return service.update_registration_status(
        auth.db, event, registration_id, payload.status, auth.user, payload.note
    )


@router.get("/public/events/{slug}/registration")
def public_registration_options(slug: str, db: Session = Depends(get_db)) -> dict:
    return service.public_registration_options(db, slug)


def _rate_limit_public_registration(request: Request) -> None:
    ip_address = get_client_ip(request) or "unknown"
    key = f"rate:public-register:{ip_address}"
    redis = get_redis()
    count = redis.incr(key)
    if count == 1:
        redis.expire(key, 60)
    if count > 20:
        raise AppError("rate_limited", "Too many registration attempts. Try again shortly.", 429)


@router.post("/public/events/{slug}/registrations", response_model=RegistrationPublic)
def public_register(
    slug: str,
    payload: RegistrationCreate,
    request: Request,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    _rate_limit_public_registration(request)
    event = service.public_event_or_404(db, slug)
    payload.registration_type = payload.registration_type if payload.registration_type in {"online", "group"} else "online"
    payload.complimentary = False
    # Import identifiers are planner-only; they must not let the public look up a registration.
    payload.external_registration_id = None
    payload.source = "eventora"
    payload.primary.external_attendee_id = None
    for companion in payload.companions:
        companion.external_attendee_id = None
    # Public keys live in their own namespace so they cannot replay an admin or import key.
    if idempotency_key:
        idempotency_key = f"public:{idempotency_key}"[:120]
    result = service.create_registration(
        db, event, payload, actor=None, public=True, idempotency_key=idempotency_key
    )
    # A matched identity may hold details this visitor did not type, so return names and codes only.
    result["participants"] = [
        {
            "id": item["id"],
            "role": item["role"],
            "attendee": {
                key: item["attendee"][key] for key in ("id", "attendee_code", "full_name")
            },
        }
        for item in result["participants"]
    ]
    result["access_token"] = service.registration_token(result["id"])
    return result
