from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.core.exceptions import NotFoundError
from app.models import Event, Organization
from app.modules.events import service
from app.modules.events.schemas import EventCreate, EventMemberCreate, EventMemberPublic, EventPublic, EventRoleAssign
from app.modules.rbac.service import require_event_permission, require_organization_permission

router = APIRouter(tags=["events"])


@router.get("/organizations/{org_id}/events", response_model=list[EventPublic])
def list_events(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[Event]:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.events.view")
    return service.list_visible_events(auth.db, auth.user_id, org_id)


@router.post("/organizations/{org_id}/events", response_model=EventPublic, dependencies=[Depends(require_csrf)])
def create_event(org_id: UUID, payload: EventCreate, auth: AuthContext = Depends(get_current_auth)) -> Event:
    organization = require_organization_permission(auth.db, auth.user_id, org_id, "organization.events.create")
    return service.create_stub_event(auth.db, organization, payload, auth.user)


@router.get("/events/{event_id}", response_model=EventPublic)
def get_event(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, "event.view")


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
