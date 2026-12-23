from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import AuthContext, get_client_ip, get_current_auth, require_csrf
from app.core.exceptions import NotFoundError
from app.core.security import hash_token
from app.models import Invitation, Organization
from app.modules.events.service import list_visible_events
from app.modules.organizations import service
from app.modules.organizations.schemas import (
    InvitationCreate,
    InvitationPublic,
    MemberPublic,
    OrganizationPublic,
    OrganizationUpdate,
    RoleAssignRequest,
    RoleCreate,
    RolePublic,
)
from app.modules.payments.service import revenue_totals
from app.modules.rbac.service import require_organization_permission, user_event_permissions
from app.modules.registrations.service import dashboard_counts

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _org(db, org_id: UUID) -> Organization:
    organization = db.get(Organization, org_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organization not found")
    return organization


@router.get("/{org_id}", response_model=OrganizationPublic)
def get_organization(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> Organization:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.view")
    return _org(auth.db, org_id)


@router.patch("/{org_id}", response_model=OrganizationPublic, dependencies=[Depends(require_csrf)])
def update_organization(
    org_id: UUID,
    payload: OrganizationUpdate,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
) -> Organization:
    organization = require_organization_permission(auth.db, auth.user_id, org_id, "organization.update")
    return service.update_organization(
        auth.db, organization, payload, auth.user, get_client_ip(request), request.headers.get("user-agent")
    )


@router.get("/{org_id}/members", response_model=list[MemberPublic])
def members(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.members.view")
    return service.list_members(auth.db, org_id)


@router.post("/{org_id}/invitations", response_model=InvitationPublic, dependencies=[Depends(require_csrf)])
def invite(org_id: UUID, payload: InvitationCreate, auth: AuthContext = Depends(get_current_auth)) -> InvitationPublic:
    organization = require_organization_permission(auth.db, auth.user_id, org_id, "organization.members.invite")
    token = service.invite_member(
        auth.db, organization, payload.email, payload.role_code, auth.user, payload.event_id
    )
    invitation = auth.db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))
    if invitation is None:
        raise NotFoundError("Invitation not found")
    return InvitationPublic(
        id=invitation.id,
        email=invitation.email,
        status=invitation.status,
        expires_at=invitation.expires_at,
        organization_id=invitation.organization_id,
        event_id=invitation.event_id,
        dev_token=token if get_settings().is_development else None,
    )


@router.get("/{org_id}/roles", response_model=list[RolePublic])
def roles(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.roles.view")
    return service.list_roles(auth.db, org_id)


@router.post("/{org_id}/roles", response_model=RolePublic, dependencies=[Depends(require_csrf)])
def create_role(org_id: UUID, payload: RoleCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.roles.manage")
    role = service.create_custom_role(auth.db, org_id, payload.name, payload.code, payload.permission_codes)
    return {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "scope": role.scope,
        "is_system": role.is_system,
        "is_custom": role.is_custom,
        "permission_codes": payload.permission_codes,
    }


@router.post("/{org_id}/members/{user_id}/roles", dependencies=[Depends(require_csrf)])
def assign_role(
    org_id: UUID,
    user_id: UUID,
    payload: RoleAssignRequest,
    auth: AuthContext = Depends(get_current_auth),
) -> dict[str, str]:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.roles.manage")
    service.assign_member_role(
        auth.db,
        organization_id=org_id,
        user_id=user_id,
        role_code=payload.role_code,
        actor=auth.user,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    return {"message": "Role assigned"}


@router.get("/{org_id}/dashboard")
def dashboard(org_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.view")
    members = service.list_members(auth.db, org_id)
    events = list_visible_events(auth.db, auth.user_id, org_id)
    counts = dashboard_counts(auth.db, [event.id for event in events])
    return {
        "events": len(events),
        "members": len(members),
        "registrations": counts["registrations"],
        "attendees": counts["attendees"],
        "revenue": revenue_totals(
            auth.db,
            [
                event.id
                for event in events
                if "payment.view"
                in user_event_permissions(auth.db, auth.user_id, org_id, event.id)
            ],
        ),
    }
