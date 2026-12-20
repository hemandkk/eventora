from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import (
    AuthContext,
    get_client_ip,
    get_current_auth,
    get_pending_mfa_auth,
    require_csrf,
)
from app.core.security import generate_token, hash_token
from app.modules.auth import service
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    MfaEnrollResponse,
    MfaVerifyRequest,
    ResetPasswordRequest,
    SessionPublic,
    TokenRequest,
    UserPublic,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, name: str, value: str, httponly: bool) -> None:
    settings = get_settings()
    response.set_cookie(
        name,
        value,
        httponly=httponly,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_seconds,
        path="/",
    )


@router.get("/csrf")
def get_csrf(response: Response) -> dict[str, str]:
    token = generate_token()
    _set_cookie(response, get_settings().csrf_cookie_name, token, httponly=False)
    return {"csrf_token": token}


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(require_csrf)])
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    user, token, csrf_payload, mfa_required = service.login(
        db,
        email=payload.email,
        password=payload.password,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    settings = get_settings()
    _set_cookie(response, settings.session_cookie_name, token, httponly=True)
    _set_cookie(response, settings.csrf_cookie_name, csrf_payload["csrf"], httponly=False)
    if mfa_required:
        return LoginResponse(mfa_required=True)
    return LoginResponse(user=UserPublic.model_validate(user), mfa_required=False)


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(response: Response, auth: AuthContext = Depends(get_current_auth)) -> dict[str, str]:
    service.logout(auth.db, auth.session_token)
    settings = get_settings()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"message": "Logged out"}


@router.get("/me", response_model=UserPublic)
def me(auth: AuthContext = Depends(get_current_auth)) -> UserPublic:
    return UserPublic.model_validate(auth.user)


@router.post("/verify-email", response_model=MessageResponse, dependencies=[Depends(require_csrf)])
def verify_email(payload: TokenRequest, db: Session = Depends(get_db)) -> MessageResponse:
    service.verify_email(db, payload.token)
    return MessageResponse(message="Email verified")


@router.post("/forgot-password", response_model=MessageResponse, dependencies=[Depends(require_csrf)])
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)) -> MessageResponse:
    token = service.request_password_reset(db, payload.email)
    dev_token = token if get_settings().is_development else None
    return MessageResponse(message="If the account exists, a reset email has been sent", dev_token=dev_token)


@router.post("/reset-password", response_model=MessageResponse, dependencies=[Depends(require_csrf)])
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> MessageResponse:
    service.reset_password(db, payload.token, payload.password)
    return MessageResponse(message="Password updated")


@router.get("/sessions", response_model=list[SessionPublic])
def sessions(auth: AuthContext = Depends(get_current_auth)) -> list[SessionPublic]:
    current_hash = hash_token(auth.session_token)
    items = []
    for record in service.list_sessions(auth.db, auth.user_id):
        item = SessionPublic.model_validate(record)
        item.current = record.session_token_hash == current_hash
        items.append(item)
    return items


@router.delete("/sessions/{session_id}", dependencies=[Depends(require_csrf)])
def revoke_session(session_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict[str, str]:
    service.revoke_session(auth.db, auth.user_id, session_id)
    return {"message": "Session revoked"}


@router.post("/mfa/enroll", response_model=MfaEnrollResponse, dependencies=[Depends(require_csrf)])
def enroll_mfa(auth: AuthContext = Depends(get_current_auth)) -> MfaEnrollResponse:
    secret, url = service.enroll_mfa(auth.db, auth.user)
    return MfaEnrollResponse(secret=secret, otpauth_url=url)


@router.post("/mfa/verify", response_model=UserPublic, dependencies=[Depends(require_csrf)])
def verify_mfa(payload: MfaVerifyRequest, auth: AuthContext = Depends(get_pending_mfa_auth)) -> UserPublic:
    service.verify_mfa(auth.db, auth.user, payload.code, auth.session_token, auth.session)
    return UserPublic.model_validate(auth.user)
