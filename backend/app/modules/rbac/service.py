import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import (
    Event,
    EventMember,
    Organization,
    OrganizationMember,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
)
from app.modules.rbac.catalog import ORG_WIDE_EVENT_ACCESS_ROLES


def _now() -> datetime:
    return datetime.now(UTC)


def active_assignments(db: Session, user_id: uuid.UUID) -> list[UserRoleAssignment]:
    now = _now()
    stmt = select(UserRoleAssignment).where(UserRoleAssignment.user_id == user_id)
    assignments = list(db.scalars(stmt))
    result: list[UserRoleAssignment] = []
    for assignment in assignments:
        if assignment.starts_at and assignment.starts_at > now:
            continue
        if assignment.ends_at and assignment.ends_at < now:
            continue
        result.append(assignment)
    return result


def permission_codes_for_role(db: Session, role_id: uuid.UUID) -> set[str]:
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
    )
    return set(db.scalars(stmt))


def get_role_by_code(
    db: Session,
    *,
    scope: str,
    code: str,
    organization_id: uuid.UUID | None = None,
    event_id: uuid.UUID | None = None,
) -> Role | None:
    stmt = select(Role).where(Role.scope == scope, Role.code == code)
    if organization_id is None:
        stmt = stmt.where(Role.organization_id.is_(None))
    else:
        stmt = stmt.where(or_(Role.organization_id.is_(None), Role.organization_id == organization_id))
    if event_id is None:
        stmt = stmt.where(Role.event_id.is_(None))
    else:
        stmt = stmt.where(or_(Role.event_id.is_(None), Role.event_id == event_id))
    roles = list(db.scalars(stmt))
    custom = [role for role in roles if role.organization_id == organization_id or role.event_id == event_id]
    if custom:
        return custom[0]
    system = [role for role in roles if role.is_system]
    return system[0] if system else None


def user_platform_permissions(db: Session, user_id: uuid.UUID) -> set[str]:
    codes: set[str] = set()
    for assignment in active_assignments(db, user_id):
        if assignment.scope_type == "platform":
            codes |= permission_codes_for_role(db, assignment.role_id)
    return codes


def user_organization_permissions(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> set[str]:
    codes: set[str] = set()
    for assignment in active_assignments(db, user_id):
        if assignment.scope_type == "organization" and assignment.organization_id == organization_id:
            codes |= permission_codes_for_role(db, assignment.role_id)
        if assignment.scope_type == "platform":
            codes |= permission_codes_for_role(db, assignment.role_id)
    return codes


def user_event_permissions(
    db: Session, user_id: uuid.UUID, organization_id: uuid.UUID, event_id: uuid.UUID
) -> set[str]:
    codes: set[str] = set()
    for assignment in active_assignments(db, user_id):
        if assignment.scope_type == "event" and assignment.event_id == event_id:
            codes |= permission_codes_for_role(db, assignment.role_id)
        if assignment.scope_type == "organization" and assignment.organization_id == organization_id:
            role = db.get(Role, assignment.role_id)
            if role and role.code in ORG_WIDE_EVENT_ACCESS_ROLES:
                codes |= permission_codes_for_role(db, assignment.role_id)
        if assignment.scope_type == "platform":
            codes |= permission_codes_for_role(db, assignment.role_id)
    return codes


def user_organization_role_codes(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> set[str]:
    codes: set[str] = set()
    for assignment in active_assignments(db, user_id):
        if assignment.scope_type == "organization" and assignment.organization_id == organization_id:
            role = db.get(Role, assignment.role_id)
            if role:
                codes.add(role.code)
    return codes


def is_platform_user(db: Session, user_id: uuid.UUID) -> bool:
    return any(assignment.scope_type == "platform" for assignment in active_assignments(db, user_id))


def require_platform_permission(db: Session, user_id: uuid.UUID, permission: str) -> None:
    if permission not in user_platform_permissions(db, user_id):
        raise ForbiddenError()


def require_organization_membership(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> Organization:
    organization = db.get(Organization, organization_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organization not found")
    if is_platform_user(db, user_id):
        return organization
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == "active",
        )
    )
    if member is None:
        raise ForbiddenError()
    if organization.status == "suspended":
        raise ForbiddenError("This organization is suspended")
    return organization


def require_organization_permission(
    db: Session, user_id: uuid.UUID, organization_id: uuid.UUID, permission: str
) -> Organization:
    organization = require_organization_membership(db, user_id, organization_id)
    if permission not in user_organization_permissions(db, user_id, organization_id):
        raise ForbiddenError()
    return organization


def can_access_event(db: Session, user_id: uuid.UUID, event: Event) -> bool:
    if is_platform_user(db, user_id) and "event.view" in user_platform_permissions(db, user_id):
        return True
    role_codes = user_organization_role_codes(db, user_id, event.organization_id)
    if role_codes & ORG_WIDE_EVENT_ACCESS_ROLES:
        return True
    member = db.scalar(
        select(EventMember).where(
            EventMember.event_id == event.id,
            EventMember.user_id == user_id,
            EventMember.status == "active",
        )
    )
    return member is not None


def require_event_access(db: Session, user_id: uuid.UUID, event_id: uuid.UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None or event.deleted_at is not None:
        raise NotFoundError("Event not found")
    organization = db.get(Organization, event.organization_id)
    if organization is None:
        raise NotFoundError("Event not found")
    if not is_platform_user(db, user_id):
        require_organization_membership(db, user_id, event.organization_id)
    if not can_access_event(db, user_id, event):
        raise ForbiddenError()
    return event


def require_event_permission(db: Session, user_id: uuid.UUID, event_id: uuid.UUID, permission: str) -> Event:
    event = require_event_access(db, user_id, event_id)
    if permission not in user_event_permissions(db, user_id, event.organization_id, event.id):
        raise ForbiddenError()
    return event


def assign_role(
    db: Session,
    *,
    user_id: uuid.UUID,
    role: Role,
    scope_type: str,
    organization_id: uuid.UUID | None = None,
    event_id: uuid.UUID | None = None,
    assigned_by: uuid.UUID | None = None,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
) -> UserRoleAssignment:
    existing = db.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.user_id == user_id,
            UserRoleAssignment.role_id == role.id,
            UserRoleAssignment.scope_type == scope_type,
            UserRoleAssignment.organization_id == organization_id,
            UserRoleAssignment.event_id == event_id,
        )
    )
    if existing:
        existing.starts_at = starts_at
        existing.ends_at = ends_at
        return existing
    assignment = UserRoleAssignment(
        user_id=user_id,
        role_id=role.id,
        scope_type=scope_type,
        organization_id=organization_id,
        event_id=event_id,
        assigned_by=assigned_by,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    db.add(assignment)
    db.flush()
    return assignment
