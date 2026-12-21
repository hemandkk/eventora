from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.modules.events import service
from app.modules.events.schemas import (
    EventBrandingPublic,
    EventBrandingUpdate,
    EventCreate,
    EventMemberCreate,
    EventMemberPublic,
    EventPublic,
    EventRoleAssign,
    EventSettingsPublic,
    EventSettingsUpdate,
    EventUpdate,
)
from app.modules.microsites.service import ensure_event_foundation, get_settings
from app.modules.rbac.service import require_event_permission, require_organization_permission

router = APIRouter(tags=["events"])


@router.get("/organizations/{org_id}/events", response_model=list[EventPublic])
def list_events(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.events.view")
    return [service.serialize_event(event) for event in service.list_visible_events(auth.db, auth.user_id, org_id)]


@router.post("/organizations/{org_id}/events", response_model=EventPublic, dependencies=[Depends(require_csrf)])
def create_event(org_id: UUID, payload: EventCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    organization = require_organization_permission(auth.db, auth.user_id, org_id, "organization.events.create")
    event, token = service.create_event(auth.db, organization, payload, auth.user)
    return service.serialize_event(event, token)


@router.get("/events/{event_id}", response_model=EventPublic)
def get_event(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.view")
    ensure_event_foundation(auth.db, event)
    from app.modules.registrations.service import ensure_registration_foundation

    ensure_registration_foundation(auth.db, event)
    return service.serialize_event(event)


@router.patch("/events/{event_id}", response_model=EventPublic, dependencies=[Depends(require_csrf)])
def update_event(event_id: UUID, payload: EventUpdate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.update")
    return service.serialize_event(service.update_event(auth.db, event, payload, auth.user))


@router.get("/events/{event_id}/settings", response_model=EventSettingsPublic)
def event_settings(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.view")
    return service.settings_public(get_settings(auth.db, event))


@router.patch("/events/{event_id}/settings", response_model=EventSettingsPublic, dependencies=[Depends(require_csrf)])
def update_event_settings(
    event_id: UUID, payload: EventSettingsUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.update")
    return service.settings_public(service.update_settings(auth.db, event, payload, auth.user))


@router.get("/events/{event_id}/branding", response_model=EventBrandingPublic)
def event_branding(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.view")
    return service.branding_response(auth.db, event)


@router.patch("/events/{event_id}/branding", response_model=EventBrandingPublic, dependencies=[Depends(require_csrf)])
def update_event_branding(
    event_id: UUID, payload: EventBrandingUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.update")
    service.update_branding(auth.db, event, payload, auth.user)
    return service.branding_response(auth.db, event)


@router.post("/events/{event_id}/publish", response_model=EventPublic, dependencies=[Depends(require_csrf)])
def publish_event(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.publish")
    return service.serialize_event(service.publish_event(auth.db, event, auth.user))


@router.post("/events/{event_id}/unpublish", response_model=EventPublic, dependencies=[Depends(require_csrf)])
def unpublish_event(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.publish")
    return service.serialize_event(service.unpublish_event(auth.db, event, auth.user))


@router.get("/events/{event_id}/members", response_model=list[EventMemberPublic])
def event_members(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.members.view")
    return service.list_event_members(auth.db, event)


@router.post("/events/{event_id}/members", dependencies=[Depends(require_csrf)])
def add_member(event_id: UUID, payload: EventMemberCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.members.manage")
    member = service.add_event_member(auth.db, event, payload.email, payload.role_code, auth.user)
    return {"id": str(member.id), "message": "Member added"}


@router.post("/events/{event_id}/members/{user_id}/roles", dependencies=[Depends(require_csrf)])
def assign_event_role(
    event_id: UUID, user_id: UUID, payload: EventRoleAssign, auth: AuthContext = Depends(get_current_auth)
) -> dict[str, str]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "event.roles.manage")
    service.assign_event_role(auth.db, event, user_id, payload.role_code, auth.user)
    return {"message": "Role assigned"}
