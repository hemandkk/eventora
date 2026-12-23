from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rls import set_rls_bypass
from app.core.security import hash_password, utcnow
from app.models import Permission, Role, RolePermission, User
from app.modules.microsites.service import seed_themes
from app.modules.rbac.catalog import (
    EVENT_ROLE_PERMISSIONS,
    ORGANIZATION_ROLE_PERMISSIONS,
    PERMISSIONS,
    PLATFORM_ROLE_PERMISSIONS,
    ROLE_NAMES,
)
from app.modules.rbac.service import assign_role


def seed_permissions(db: Session) -> dict[str, Permission]:
    existing = {item.code: item for item in db.scalars(select(Permission))}
    for code, name, module in PERMISSIONS:
        if code not in existing:
            permission = Permission(code=code, name=name, module=module)
            db.add(permission)
            existing[code] = permission
    db.flush()
    return existing


def _ensure_role(db: Session, *, scope: str, code: str) -> Role:
    role = db.scalar(select(Role).where(Role.scope == scope, Role.code == code, Role.is_system.is_(True)))
    if role:
        return role
    role = Role(scope=scope, code=code, name=ROLE_NAMES[code], is_system=True, is_custom=False)
    db.add(role)
    db.flush()
    return role


def _sync_role_permissions(db: Session, role: Role, permission_map: dict[str, Permission], codes: list[str] | str) -> None:
    wanted = set(permission_map) if codes == "*" else set(codes)
    current = {
        rp.permission_id
        for rp in db.scalars(select(RolePermission).where(RolePermission.role_id == role.id))
    }
    for code in wanted:
        permission = permission_map.get(code)
        if permission and permission.id not in current:
            db.add(RolePermission(role_id=role.id, permission_id=permission.id))
    db.flush()


def seed_roles(db: Session, permission_map: dict[str, Permission]) -> dict[str, Role]:
    roles: dict[str, Role] = {}
    for code, perms in PLATFORM_ROLE_PERMISSIONS.items():
        role = _ensure_role(db, scope="platform", code=code)
        _sync_role_permissions(db, role, permission_map, perms)
        roles[code] = role
    for code, perms in ORGANIZATION_ROLE_PERMISSIONS.items():
        role = _ensure_role(db, scope="organization", code=code)
        assigned = list(permission_map) if perms == "*" else perms
        if perms == "*":
            assigned = [code_ for code_ in permission_map if not code_.startswith("platform.")]
        _sync_role_permissions(db, role, permission_map, assigned)
        roles[code] = role
    for code, perms in EVENT_ROLE_PERMISSIONS.items():
        role = _ensure_role(db, scope="event", code=code)
        assigned = [
            code_
            for code_ in permission_map
            if code_.startswith(
                (
                    "event.",
                    "registration.",
                    "attendee.",
                    "payment.",
                    "ticket.",
                    "access.",
                    "badge.",
                    "microsite.",
                    "form.",
                    "package.",
                    "import.",
                )
            )
        ] if perms == "*" else perms
        _sync_role_permissions(db, role, permission_map, assigned)
        roles[code] = role
    return roles


def seed_superadmin(db: Session, roles: dict[str, Role]) -> User:
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == settings.seed_superadmin_email.lower()))
    if user is None:
        user = User(
            email=settings.seed_superadmin_email.lower(),
            password_hash=hash_password(settings.seed_superadmin_password),
            full_name=settings.seed_superadmin_name,
            email_verified_at=utcnow(),
            is_active=True,
        )
        db.add(user)
        db.flush()
    assign_role(db, user_id=user.id, role=roles["super_admin"], scope_type="platform")
    return user


def run_seed(db: Session) -> None:
    set_rls_bypass(db, True)
    permission_map = seed_permissions(db)
    roles = seed_roles(db, permission_map)
    seed_themes(db)
    seed_superadmin(db, roles)
    db.commit()
