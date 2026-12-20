import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.slugs import slugify
from app.models import Event, EventMember, Organization, Role, User, UserRoleAssignment
from app.modules.audit.service import write_audit
from app.modules.events.schemas import EventCreate
from app.modules.rbac.catalog import ORG_WIDE_EVENT_ACCESS_ROLES
from app.modules.rbac.service import (
    assign_role,
    can_access_event,
    get_role_by_code,
    is_platform_user,
    user_organization_role_codes,
)


def unique_event_slug(db: Session, base: str) -> str:
    slug = slugify(base)
    candidate = slug
    index = 2
    while db.scalar(select(Event).where(Event.slug == candidate)):
        candidate = f"{slug}-{index}"
        index += 1
    return candidate


def create_stub_event(db: Session, organization: Organization, payload: EventCreate, actor: User) -> Event:
    event = Event(
        organization_id=organization.id,
        title=payload.title,
        slug=unique_event_slug(db, payload.slug or payload.title),
        timezone=payload.timezone,
        description=payload.description,
        status="draft",
        visibility="private",
    )
    db.add(event)
    db.flush()
    owner_role = get_role_by_code(db, scope="event", code="event_owner")
    if owner_role:
        db.add(
            EventMember(
                organization_id=organization.id,
                event_id=event.id,
                user_id=actor.id,
                status="active",
            )
        )
        assign_role(
            db,
            user_id=actor.id,
            role=owner_role,
            scope_type="event",
            organization_id=organization.id,
            event_id=event.id,
            assigned_by=actor.id,
        )
    write_audit(
        db,
        action="event.create",
        resource_type="event",
        actor_user_id=actor.id,
        organization_id=organization.id,
        event_id=event.id,
        resource_id=str(event.id),
    )
    db.flush()
    return event


def list_visible_events(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> list[Event]:
    events = list(
        db.scalars(
            select(Event).where(Event.organization_id == organization_id, Event.deleted_at.is_(None)).order_by(Event.created_at.desc())
        )
    )
    if is_platform_user(db, user_id):
        return events
    role_codes = user_organization_role_codes(db, user_id, organization_id)
    if role_codes & ORG_WIDE_EVENT_ACCESS_ROLES:
        return events
    return [event for event in events if can_access_event(db, user_id, event)]


def list_event_members(db: Session, event: Event) -> list[dict]:
    members = list(db.scalars(select(EventMember).where(EventMember.event_id == event.id)))
    result = []
    for member in members:
        user = db.get(User, member.user_id)
        if user is None:
            continue
        assignments = db.scalars(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.event_id == event.id,
                UserRoleAssignment.scope_type == "event",
            )
        )
        roles = []
        for assignment in assignments:
            role = db.get(Role, assignment.role_id)
            if role:
                roles.append(role.code)
        result.append(
            {
                "id": member.id,
                "user_id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "status": member.status,
                "roles": roles,
            }
        )
    return result


def add_event_member(db: Session, event: Event, email: str, role_code: str, actor: User) -> EventMember:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        raise NotFoundError("User must already have an Eventora account or be invited first")
    org_member_exists = True
    from app.models import OrganizationMember

    membership = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == event.organization_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if membership is None:
        db.add(OrganizationMember(organization_id=event.organization_id, user_id=user.id, status="active"))
    existing = db.scalar(
        select(EventMember).where(EventMember.event_id == event.id, EventMember.user_id == user.id)
    )
    if existing:
        raise ConflictError("User is already an event member")
    member = EventMember(
        organization_id=event.organization_id, event_id=event.id, user_id=user.id, status="active"
    )
    db.add(member)
    role = get_role_by_code(db, scope="event", code=role_code, event_id=event.id)
    if role is None:
        raise NotFoundError("Role not found")
    assign_role(
        db,
        user_id=user.id,
        role=role,
        scope_type="event",
        organization_id=event.organization_id,
        event_id=event.id,
        assigned_by=actor.id,
    )
    write_audit(
        db,
        action="event.member.add",
        resource_type="event_member",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(user.id),
        metadata={"role": role_code},
    )
    db.flush()
    return member


def assign_event_role(db: Session, event: Event, user_id: uuid.UUID, role_code: str, actor: User) -> None:
    member = db.scalar(select(EventMember).where(EventMember.event_id == event.id, EventMember.user_id == user_id))
    if member is None:
        raise NotFoundError("Event member not found")
    role = get_role_by_code(db, scope="event", code=role_code, event_id=event.id)
    if role is None:
        raise NotFoundError("Role not found")
    assign_role(
        db,
        user_id=user_id,
        role=role,
        scope_type="event",
        organization_id=event.organization_id,
        event_id=event.id,
        assigned_by=actor.id,
    )
    write_audit(
        db,
        action="role.assign",
        resource_type="user_role_assignment",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(user_id),
        metadata={"role": role_code},
    )
