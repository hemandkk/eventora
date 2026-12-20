import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.models import User
from app.core.rls import set_rls_user
from app.modules.auth.session_store import get_session, save_session
from app.modules.rbac.service import is_platform_user
from app.modules.rbac.service import (
    require_event_permission,
    require_organization_permission,
    require_platform_permission,
)


@dataclass
class AuthContext:
    user: User
    session_token: str
    session: dict[str, Any]
    db: Session
    request: Request

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id


def get_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_current_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise UnauthorizedError()
    session = get_session(token)
    if not session:
        raise UnauthorizedError("Session expired")
    if session.get("mfa_pending"):
        raise UnauthorizedError("MFA verification required")
    user = db.get(User, uuid.UUID(session["user_id"]))
    if user is None or not user.is_active or user.deleted_at is not None:
        raise UnauthorizedError("Account is inactive")
    set_rls_user(db, str(user.id), is_platform_user(db, user.id))
    save_session(token, session)
    return AuthContext(user=user, session_token=token, session=session, db=db, request=request)


def get_pending_mfa_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise UnauthorizedError()
    session = get_session(token)
    if not session:
        raise UnauthorizedError("Session expired")
    user = db.get(User, uuid.UUID(session["user_id"]))
    if user is None or not user.is_active:
        raise UnauthorizedError()
    return AuthContext(user=user, session_token=token, session=session, db=db, request=request)


def require_csrf(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    settings = get_settings()
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or cookie_token != header_token:
        raise ForbiddenError("Invalid CSRF token")


def platform_permission(permission: str):
    def dependency(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        require_platform_permission(auth.db, auth.user_id, permission)
        return auth

    return dependency


def organization_permission(permission: str):
    def dependency(org_id: uuid.UUID, auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        require_organization_permission(auth.db, auth.user_id, org_id, permission)
        return auth

    return dependency


def event_permission(permission: str):
    def dependency(event_id: uuid.UUID, auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        require_event_permission(auth.db, auth.user_id, event_id, permission)
        return auth

    return dependency
