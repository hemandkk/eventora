import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import utcnow
from app.core.slugs import slugify
from app.models import (
    Event,
    EventBranding,
    EventMember,
    EventSettings,
    Organization,
    Role,
    User,
    UserRoleAssignment,
)
from app.modules.audit.service import write_audit
from app.modules.events.schemas import (
    EventBrandingUpdate,
    EventCreate,
    EventSettingsUpdate,
    EventUpdate,
)
from app.modules.microsites.service import (
    apply_theme,
    branding_public,
    ensure_event_foundation,
    get_branding,
)
from app.modules.microsites.service import get_settings as get_event_settings
from app.modules.organizations.service import create_invitation
from app.modules.rbac.catalog import ORG_WIDE_EVENT_ACCESS_ROLES
from app.modules.rbac.service import (
    assign_role,
    can_access_event,
    get_role_by_code,
    is_platform_user,
    user_organization_role_codes,
)

ALLOWED_VISIBILITY = {"private", "public", "unlisted"}


def unique_event_slug(db: Session, base: str, exclude_id: uuid.UUID | None = None) -> str:
    slug = slugify(base)
    candidate = slug
    index = 2
    while True:
        stmt = select(Event).where(Event.slug == candidate)
        if exclude_id:
            stmt = stmt.where(Event.id != exclude_id)
        if db.scalar(stmt) is None:
            return candidate
        candidate = f"{slug}-{index}"
        index += 1


def serialize_event(event: Event, admin_invitation_token: str | None = None) -> dict:
    return {
        "id": event.id,
        "organization_id": event.organization_id,
        "title": event.title,
        "slug": event.slug,
        "timezone": event.timezone,
        "status": event.status,
        "visibility": event.visibility,
        "description": event.description,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "venue": event.venue,
        "location": event.location,
        "category": event.category,
        "event_type": event.event_type,
        "published_at": event.published_at,
        "public_path": f"/e/{event.slug}",
        "created_at": event.created_at,
        "admin_invitation_token": admin_invitation_token if get_settings().is_development else None,
    }


def create_event(db: Session, organization: Organization, payload: EventCreate, actor: User) -> tuple[Event, str | None]:
    if payload.visibility not in ALLOWED_VISIBILITY:
        raise AppError("invalid_visibility", "Visibility must be private, public, or unlisted", 400)
    if payload.slug:
        requested = slugify(payload.slug)
        if db.scalar(select(Event).where(Event.slug == requested)):
            raise ConflictError("This public slug is already in use")
        slug = requested
    else:
        slug = unique_event_slug(db, payload.title)
    event = Event(
        organization_id=organization.id,
        title=payload.title,
        slug=slug,
        timezone=payload.timezone,
        description=payload.description,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        venue=payload.venue,
        location=payload.location,
        category=payload.category,
        event_type=payload.event_type,
        status="draft",
        visibility=payload.visibility,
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
    ensure_event_foundation(db, event, payload.theme_code)
    from app.modules.registrations.service import ensure_registration_foundation

    ensure_registration_foundation(db, event)
    settings = get_event_settings(db, event)
    settings.contact_email = str(payload.contact_email) if payload.contact_email else None
    settings.contact_phone = payload.contact_phone
    invite_token = None
    if payload.admin_email:
        admin_role = get_role_by_code(db, scope="event", code="event_admin")
        if admin_role is None:
            raise NotFoundError("Event admin role not found")
        existing_user = db.scalar(select(User).where(User.email == str(payload.admin_email).lower()))
        if existing_user and existing_user.id != actor.id:
            add_event_member(db, event, existing_user.email, "event_admin", actor)
        elif existing_user is None:
            invite_token = create_invitation(
                db,
                organization=organization,
                email=str(payload.admin_email).lower(),
                role=admin_role,
                invited_by=actor,
                event_id=event.id,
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
    return event, invite_token


def update_event(db: Session, event: Event, payload: EventUpdate, actor: User) -> Event:
    data = payload.model_dump(exclude_unset=True)
    if "visibility" in data and data["visibility"] not in ALLOWED_VISIBILITY:
        raise AppError("invalid_visibility", "Visibility must be private, public, or unlisted", 400)
    if data.get("slug"):
        requested = slugify(data["slug"])
        clash = db.scalar(select(Event).where(Event.slug == requested, Event.id != event.id))
        if clash:
            raise ConflictError("This public slug is already in use")
        data["slug"] = requested
    for key, value in data.items():
        setattr(event, key, value)
    write_audit(
        db,
        action="event.update",
        resource_type="event",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(event.id),
    )
    db.flush()
    return event


def update_settings(db: Session, event: Event, payload: EventSettingsUpdate, actor: User) -> EventSettings:
    settings = get_event_settings(db, event)
    data = payload.model_dump(exclude_unset=True)
    if "contact_email" in data and data["contact_email"] is not None:
        data["contact_email"] = str(data["contact_email"])
    for key, value in data.items():
        setattr(settings, key, value)
    write_audit(
        db,
        action="event.settings.update",
        resource_type="event_settings",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(event.id),
    )
    db.flush()
    return settings


def update_branding(db: Session, event: Event, payload: EventBrandingUpdate, actor: User) -> EventBranding:
    branding = get_branding(db, event)
    data = payload.model_dump(exclude_unset=True)
    theme_code = data.pop("theme_code", None)
    if theme_code:
        branding = apply_theme(db, event, theme_code)
    for key, value in data.items():
        setattr(branding, key, value)
    write_audit(
        db,
        action="event.branding.update",
        resource_type="event_branding",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(event.id),
    )
    db.flush()
    return branding


def publish_event(db: Session, event: Event, actor: User) -> Event:
    ensure_event_foundation(db, event)
    if event.visibility == "private":
        event.visibility = "public"
    event.status = "published"
    event.published_at = utcnow()
    write_audit(
        db,
        action="event.publish",
        resource_type="event",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(event.id),
    )
    db.flush()
    return event


def unpublish_event(db: Session, event: Event, actor: User) -> Event:
    event.status = "draft"
    event.published_at = None
    write_audit(
        db,
        action="event.unpublish",
        resource_type="event",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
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


def settings_public(settings: EventSettings) -> dict:
    return {
        "event_id": settings.event_id,
        "registration_open": settings.registration_open,
        "approval_required": settings.approval_required,
        "contact_email": settings.contact_email,
        "contact_phone": settings.contact_phone,
        "config": settings.config,
    }


def branding_response(db: Session, event: Event) -> dict:
    return branding_public(db, get_branding(db, event))
