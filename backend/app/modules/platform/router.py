from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import AuthContext, get_client_ip, platform_permission, require_csrf
from app.core.exceptions import NotFoundError
from app.models import Event, Organization, User
from app.modules.organizations import service as org_service
from app.modules.organizations.schemas import OrganizationCreate, OrganizationPublic, OrganizationUpdate
from app.modules.rbac.service import require_platform_permission

router = APIRouter(prefix="/platform", tags=["platform"])


@router.get("/dashboard")
def dashboard(auth: AuthContext = Depends(platform_permission("platform.dashboard.view"))) -> dict:
    db = auth.db
    total_planners = db.scalar(select(func.count()).select_from(Organization).where(Organization.deleted_at.is_(None))) or 0
    active_planners = db.scalar(
        select(func.count()).select_from(Organization).where(Organization.status == "active", Organization.deleted_at.is_(None))
    ) or 0
    suspended_planners = db.scalar(
        select(func.count()).select_from(Organization).where(Organization.status == "suspended")
    ) or 0
    total_events = db.scalar(select(func.count()).select_from(Event).where(Event.deleted_at.is_(None))) or 0
    total_users = db.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None))) or 0
    return {
        "total_planners": total_planners,
        "active_planners": active_planners,
        "suspended_planners": suspended_planners,
        "total_events": total_events,
        "total_users": total_users,
        "total_registrations": None,
        "platform_revenue": None,
        "notes": {
            "total_registrations": "Available after Phase 3",
            "platform_revenue": "Available after Phase 8",
        },
    }


@router.get("/organizations")
def list_organizations(
    search: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: AuthContext = Depends(platform_permission("platform.organization.view")),
) -> dict:
    items, total = org_service.list_organizations(auth.db, search=search, status=status, page=page, page_size=page_size)
    return {
        "items": [OrganizationPublic.model_validate(item).model_dump() for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/organizations", dependencies=[Depends(require_csrf)])
def create_organization(
    payload: OrganizationCreate,
    request: Request,
    auth: AuthContext = Depends(platform_permission("platform.organization.create")),
) -> dict:
    organization, invite_token = org_service.create_organization(
        auth.db, payload, auth.user, get_client_ip(request), request.headers.get("user-agent")
    )
    return {
        "organization": OrganizationPublic.model_validate(organization).model_dump(),
        "owner_invitation_token": invite_token if get_settings().is_development else None,
    }


@router.get("/organizations/{org_id}", response_model=OrganizationPublic)
def get_organization(org_id: UUID, auth: AuthContext = Depends(platform_permission("platform.organization.view"))) -> Organization:
    organization = auth.db.get(Organization, org_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    return organization


@router.patch("/organizations/{org_id}", response_model=OrganizationPublic, dependencies=[Depends(require_csrf)])
def update_organization(
    org_id: UUID,
    payload: OrganizationUpdate,
    request: Request,
    auth: AuthContext = Depends(platform_permission("platform.organization.update")),
) -> Organization:
    organization = auth.db.get(Organization, org_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    return org_service.update_organization(
        auth.db, organization, payload, auth.user, get_client_ip(request), request.headers.get("user-agent")
    )


@router.post("/organizations/{org_id}/suspend", response_model=OrganizationPublic, dependencies=[Depends(require_csrf)])
def suspend_organization(
    org_id: UUID,
    request: Request,
    auth: AuthContext = Depends(platform_permission("platform.organization.suspend")),
) -> Organization:
    organization = auth.db.get(Organization, org_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    return org_service.set_organization_status(
        auth.db, organization, "suspended", auth.user, get_client_ip(request), request.headers.get("user-agent")
    )


@router.post("/organizations/{org_id}/activate", response_model=OrganizationPublic, dependencies=[Depends(require_csrf)])
def activate_organization(
    org_id: UUID,
    request: Request,
    auth: AuthContext = Depends(platform_permission("platform.organization.suspend")),
) -> Organization:
    organization = auth.db.get(Organization, org_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    return org_service.set_organization_status(
        auth.db, organization, "active", auth.user, get_client_ip(request), request.headers.get("user-agent")
    )


@router.get("/organizations/{org_id}/users")
def organization_users(org_id: UUID, auth: AuthContext = Depends(platform_permission("platform.organization.view"))) -> list[dict]:
    return org_service.list_members(auth.db, org_id)


@router.get("/organizations/{org_id}/events")
def organization_events(org_id: UUID, auth: AuthContext = Depends(platform_permission("platform.organization.view"))) -> list[dict]:
    from app.modules.events.schemas import EventPublic
    from app.modules.events.service import list_visible_events

    events = list_visible_events(auth.db, auth.user_id, org_id)
    return [EventPublic.model_validate(event).model_dump() for event in events]
