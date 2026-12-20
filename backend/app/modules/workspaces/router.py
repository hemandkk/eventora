from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.core.exceptions import ForbiddenError
from app.models import Event, EventMember, Organization, OrganizationMember
from app.modules.auth.session_store import save_session
from app.modules.rbac.service import can_access_event, is_platform_user, user_platform_permissions

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class WorkspaceSelect(BaseModel):
    type: str
    organization_id: UUID | None = None
    event_id: UUID | None = None


@router.get("")
def list_workspaces(auth: AuthContext = Depends(get_current_auth)) -> dict:
    items: list[dict] = []
    if is_platform_user(auth.db, auth.user_id) and user_platform_permissions(auth.db, auth.user_id):
        items.append({"type": "platform", "id": "platform", "name": "Eventora Platform", "href": "/platform"})

    memberships = auth.db.scalars(
        select(OrganizationMember).where(
            OrganizationMember.user_id == auth.user_id, OrganizationMember.status == "active"
        )
    )
    for membership in memberships:
        organization = auth.db.get(Organization, membership.organization_id)
        if organization is None or organization.deleted_at is not None or organization.status == "suspended":
            continue
        items.append(
            {
                "type": "organization",
                "id": str(organization.id),
                "name": organization.name,
                "href": f"/planner/{organization.id}",
            }
        )

    event_memberships = auth.db.scalars(
        select(EventMember).where(EventMember.user_id == auth.user_id, EventMember.status == "active")
    )
    seen_events: set[str] = set()
    for membership in event_memberships:
        event = auth.db.get(Event, membership.event_id)
        if event is None or event.deleted_at is not None:
            continue
        organization = auth.db.get(Organization, event.organization_id)
        if organization is None or organization.status == "suspended":
            continue
        if not can_access_event(auth.db, auth.user_id, event):
            continue
        seen_events.add(str(event.id))
        items.append(
            {
                "type": "event",
                "id": str(event.id),
                "name": event.title,
                "organization_id": str(event.organization_id),
                "href": f"/events/{event.id}",
            }
        )
    return {"items": items, "active": auth.session.get("workspace")}


@router.post("/select", dependencies=[Depends(require_csrf)])
def select_workspace(payload: WorkspaceSelect, auth: AuthContext = Depends(get_current_auth)) -> dict:
    workspaces = list_workspaces(auth)["items"]
    match = next(
        (
            item
            for item in workspaces
            if (
                (payload.type == "platform" and item["type"] == "platform")
                or (
                    payload.type == "organization"
                    and item["id"] == str(payload.organization_id)
                )
                or (payload.type == "event" and item["id"] == str(payload.event_id))
            )
        ),
        None,
    )
    if match is None and payload.type == "event" and payload.event_id:
        event = auth.db.get(Event, payload.event_id)
        if event and can_access_event(auth.db, auth.user_id, event):
            match = {
                "type": "event",
                "id": str(event.id),
                "name": event.title,
                "href": f"/events/{event.id}",
            }
    if (
        match is None
        and payload.type == "organization"
        and payload.organization_id
        and is_platform_user(auth.db, auth.user_id)
    ):
        organization = auth.db.get(Organization, payload.organization_id)
        if organization:
            match = {
                "type": "organization",
                "id": str(organization.id),
                "name": organization.name,
                "href": f"/planner/{organization.id}",
            }
    if match is None:
        raise ForbiddenError("Workspace is not available")
    auth.session["workspace"] = match
    save_session(auth.session_token, auth.session)
    return {"workspace": match}
