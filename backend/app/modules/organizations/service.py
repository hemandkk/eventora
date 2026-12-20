import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import expires_in, generate_token, hash_password, hash_token, utcnow
from app.core.slugs import slugify
from app.integrations.email.service import send_email
from app.models import (
    Event,
    Invitation,
    Organization,
    OrganizationMember,
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
)
from app.modules.audit.service import write_audit
from app.modules.organizations.schemas import OrganizationCreate, OrganizationUpdate
from app.modules.rbac.service import assign_role, get_role_by_code, permission_codes_for_role


def unique_slug(db: Session, base: str) -> str:
    slug = slugify(base)
    candidate = slug
    index = 2
    while db.scalar(select(Organization).where(Organization.slug == candidate)):
        candidate = f"{slug}-{index}"
        index += 1
    return candidate


def create_organization(
    db: Session, payload: OrganizationCreate, actor: User, ip_address: str | None, user_agent: str | None
) -> tuple[Organization, str | None]:
    organization = Organization(
        name=payload.name,
        slug=unique_slug(db, payload.slug or payload.name),
        description=payload.description,
        contact_name=payload.contact_name,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        address=payload.address,
        country=payload.country,
        website=payload.website,
        tax_info=payload.tax_info,
        status="active",
    )
    db.add(organization)
    db.flush()

    owner_role = get_role_by_code(db, scope="organization", code="planner_owner")
    if owner_role is None:
        raise AppError("seed_missing", "Planner owner role is not seeded", 500)

    owner = db.scalar(select(User).where(User.email == payload.owner_email.lower()))
    invite_token = None
    if owner:
        _ensure_org_member(db, organization.id, owner.id)
        assign_role(
            db,
            user_id=owner.id,
            role=owner_role,
            scope_type="organization",
            organization_id=organization.id,
            assigned_by=actor.id,
        )
    else:
        invite_token = create_invitation(
            db,
            organization=organization,
            email=payload.owner_email.lower(),
            role=owner_role,
            invited_by=actor,
            event_id=None,
        )

    write_audit(
        db,
        action="organization.create",
        resource_type="organization",
        actor_user_id=actor.id,
        organization_id=organization.id,
        resource_id=str(organization.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"owner_email": payload.owner_email.lower()},
    )
    return organization, invite_token


def _ensure_org_member(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID) -> OrganizationMember:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member:
        member.status = "active"
        return member
    member = OrganizationMember(organization_id=organization_id, user_id=user_id, status="active")
    db.add(member)
    db.flush()
    return member


def update_organization(
    db: Session,
    organization: Organization,
    payload: OrganizationUpdate,
    actor: User,
    ip_address: str | None,
    user_agent: str | None,
) -> Organization:
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(organization, key, str(value) if key == "email" and value is not None else value)
    write_audit(
        db,
        action="organization.update",
        resource_type="organization",
        actor_user_id=actor.id,
        organization_id=organization.id,
        resource_id=str(organization.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.flush()
    return organization


def set_organization_status(
    db: Session,
    organization: Organization,
    status: str,
    actor: User,
    ip_address: str | None,
    user_agent: str | None,
) -> Organization:
    organization.status = status
    write_audit(
        db,
        action=f"organization.{status}",
        resource_type="organization",
        actor_user_id=actor.id,
        organization_id=organization.id,
        resource_id=str(organization.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.flush()
    return organization


def list_organizations(
    db: Session, *, search: str | None, status: str | None, page: int, page_size: int
) -> tuple[list[Organization], int]:
    stmt = select(Organization).where(Organization.deleted_at.is_(None))
    count_stmt = select(func.count()).select_from(Organization).where(Organization.deleted_at.is_(None))
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern)))
        count_stmt = count_stmt.where(or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern)))
    if status:
        stmt = stmt.where(Organization.status == status)
        count_stmt = count_stmt.where(Organization.status == status)
    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(stmt.order_by(Organization.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    )
    return items, total


def list_members(db: Session, organization_id: uuid.UUID) -> list[dict]:
    members = list(
        db.scalars(select(OrganizationMember).where(OrganizationMember.organization_id == organization_id))
    )
    result = []
    for member in members:
        user = db.get(User, member.user_id)
        if user is None:
            continue
        assignments = db.scalars(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.organization_id == organization_id,
                UserRoleAssignment.scope_type == "organization",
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


def create_invitation(
    db: Session,
    *,
    organization: Organization,
    email: str,
    role: Role,
    invited_by: User,
    event_id: uuid.UUID | None,
) -> str:
    token = generate_token()
    invitation = Invitation(
        organization_id=organization.id,
        event_id=event_id,
        email=email.lower(),
        role_id=role.id,
        invited_by=invited_by.id,
        token_hash=hash_token(token),
        expires_at=expires_in(hours=72),
        status="pending",
    )
    db.add(invitation)
    db.flush()
    send_email(
        to_email=email.lower(),
        subject=f"You're invited to {organization.name} on Eventora",
        body=f"Accept your invitation: {get_settings().frontend_url}/invitations/accept?token={token}",
    )
    write_audit(
        db,
        action="invitation.create",
        resource_type="invitation",
        actor_user_id=invited_by.id,
        organization_id=organization.id,
        event_id=event_id,
        resource_id=str(invitation.id),
        metadata={"email": email.lower(), "role": role.code},
    )
    return token


def invite_member(
    db: Session,
    organization: Organization,
    email: str,
    role_code: str,
    actor: User,
    event_id: uuid.UUID | None,
) -> str:
    scope = "event" if event_id else "organization"
    role = get_role_by_code(
        db, scope=scope, code=role_code, organization_id=organization.id, event_id=event_id
    )
    if role is None:
        raise NotFoundError("Role not found")
    return create_invitation(
        db,
        organization=organization,
        email=email,
        role=role,
        invited_by=actor,
        event_id=event_id,
    )


def accept_invitation(
    db: Session, *, token: str, full_name: str | None, password: str | None
) -> User:
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))
    if invitation is None or invitation.status != "pending" or invitation.expires_at < utcnow():
        raise AppError("invalid_token", "Invitation is invalid or expired")
    user = db.scalar(select(User).where(User.email == invitation.email))
    if user is None:
        if not password or not full_name:
            raise AppError("account_required", "Full name and password are required to activate this account")
        user = User(
            email=invitation.email,
            password_hash=hash_password(password),
            full_name=full_name,
            email_verified_at=utcnow(),
            is_active=True,
        )
        db.add(user)
        db.flush()
    _ensure_org_member(db, invitation.organization_id, user.id)
    role = db.get(Role, invitation.role_id)
    if role is None:
        raise NotFoundError("Role not found")
    if invitation.event_id:
        from app.models import EventMember

        existing = db.scalar(
            select(EventMember).where(EventMember.event_id == invitation.event_id, EventMember.user_id == user.id)
        )
        if existing is None:
            event = db.get(Event, invitation.event_id)
            if event is None:
                raise NotFoundError("Event not found")
            db.add(
                EventMember(
                    organization_id=invitation.organization_id,
                    event_id=invitation.event_id,
                    user_id=user.id,
                )
            )
        assign_role(
            db,
            user_id=user.id,
            role=role,
            scope_type="event",
            organization_id=invitation.organization_id,
            event_id=invitation.event_id,
        )
    else:
        assign_role(
            db,
            user_id=user.id,
            role=role,
            scope_type="organization",
            organization_id=invitation.organization_id,
        )
    invitation.status = "accepted"
    invitation.accepted_at = utcnow()
    write_audit(
        db,
        action="invitation.accept",
        resource_type="invitation",
        actor_user_id=user.id,
        organization_id=invitation.organization_id,
        event_id=invitation.event_id,
        resource_id=str(invitation.id),
    )
    db.flush()
    return user


def list_roles(db: Session, organization_id: uuid.UUID) -> list[dict]:
    roles = list(
        db.scalars(
            select(Role).where(
                Role.scope == "organization",
                or_(Role.organization_id.is_(None), Role.organization_id == organization_id),
            )
        )
    )
    result = []
    for role in roles:
        result.append(
            {
                "id": role.id,
                "code": role.code,
                "name": role.name,
                "scope": role.scope,
                "is_system": role.is_system,
                "is_custom": role.is_custom,
                "permission_codes": sorted(permission_codes_for_role(db, role.id)),
            }
        )
    return result


def create_custom_role(db: Session, organization_id: uuid.UUID, name: str, code: str, permission_codes: list[str]) -> Role:
    existing = db.scalar(
        select(Role).where(Role.scope == "organization", Role.organization_id == organization_id, Role.code == code)
    )
    if existing:
        raise ConflictError("A role with this code already exists")
    role = Role(
        scope="organization",
        organization_id=organization_id,
        code=code,
        name=name,
        is_system=False,
        is_custom=True,
    )
    db.add(role)
    db.flush()
    permissions = list(db.scalars(select(Permission).where(Permission.code.in_(permission_codes))))
    if len(permissions) != len(set(permission_codes)):
        raise AppError("invalid_permission", "One or more permissions are invalid")
    for permission in permissions:
        db.add(RolePermission(role_id=role.id, permission_id=permission.id))
    db.flush()
    return role


def assign_member_role(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    role_code: str,
    actor: User,
    starts_at,
    ends_at,
) -> None:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id, OrganizationMember.user_id == user_id
        )
    )
    if member is None:
        raise NotFoundError("Member not found")
    role = get_role_by_code(db, scope="organization", code=role_code, organization_id=organization_id)
    if role is None:
        raise NotFoundError("Role not found")
    assign_role(
        db,
        user_id=user_id,
        role=role,
        scope_type="organization",
        organization_id=organization_id,
        assigned_by=actor.id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    write_audit(
        db,
        action="role.assign",
        resource_type="user_role_assignment",
        actor_user_id=actor.id,
        organization_id=organization_id,
        resource_id=str(user_id),
        metadata={"role": role_code},
    )
