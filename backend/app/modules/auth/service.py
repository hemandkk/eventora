import uuid

import pyotp
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, UnauthorizedError
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    expires_in,
    generate_token,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.integrations.email.service import send_email
from app.models import EmailToken, LoginHistory, MfaFactor, User, UserSession
from app.modules.audit.service import write_audit
from app.modules.auth.session_store import (
    clear_login_attempts,
    create_session_payload,
    delete_session,
    increment_login_attempts,
    login_attempts,
    save_session,
)


def _issue_email_token(db: Session, user: User, purpose: str, hours: int = 24) -> str:
    token = generate_token()
    db.add(
        EmailToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(token),
            expires_at=expires_in(hours=hours),
        )
    )
    db.flush()
    return token


def create_user_session_record(
    db: Session, user: User, token: str, ip_address: str | None, user_agent: str | None
) -> UserSession:
    record = UserSession(
        user_id=user.id,
        session_token_hash=hash_token(token),
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=expires_in(seconds=get_settings().session_ttl_seconds),
        last_seen_at=utcnow(),
    )
    db.add(record)
    db.flush()
    return record


def login(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: str | None,
    user_agent: str | None,
) -> tuple[User, str, dict, bool]:
    settings = get_settings()
    if login_attempts(email) >= settings.login_max_attempts:
        raise AppError("locked", "Too many failed login attempts. Try again later.", 429)

    user = db.scalar(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))
    success = bool(user and user.is_active and verify_password(password, user.password_hash))
    db.add(
        LoginHistory(
            user_id=user.id if user else None,
            email_attempted=email.lower(),
            success=success,
            failure_reason=None if success else "invalid_credentials",
            ip_address=ip_address,
            user_agent=user_agent,
        )
    )
    write_audit(
        db,
        action="auth.login.success" if success else "auth.login.failure",
        resource_type="user",
        actor_user_id=user.id if user and success else None,
        resource_id=str(user.id) if user else None,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"email": email.lower()},
    )
    if not success or user is None:
        increment_login_attempts(email)
        raise UnauthorizedError("Invalid email or password")
    if user.email_verified_at is None:
        raise UnauthorizedError("Email verification required")

    clear_login_attempts(email)
    mfa_required = user.mfa_enabled
    token, payload = create_session_payload(user.id, mfa_pending=mfa_required)
    create_user_session_record(db, user, token, ip_address, user_agent)
    if not mfa_required:
        user.last_login_at = utcnow()
    return user, token, payload, mfa_required


def logout(db: Session, token: str) -> None:
    record = db.scalar(select(UserSession).where(UserSession.session_token_hash == hash_token(token)))
    if record and record.revoked_at is None:
        record.revoked_at = utcnow()
    delete_session(token)


def request_password_reset(db: Session, email: str) -> str | None:
    user = db.scalar(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))
    if user is None:
        return None
    token = _issue_email_token(db, user, "password_reset", hours=2)
    send_email(
        to_email=user.email,
        subject="Reset your Eventora password",
        body=f"Reset your password: {get_settings().frontend_url}/reset-password?token={token}",
    )
    return token


def reset_password(db: Session, token: str, password: str) -> None:
    record = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(token),
            EmailToken.purpose == "password_reset",
        )
    )
    if record is None or record.consumed_at is not None or record.expires_at < utcnow():
        raise AppError("invalid_token", "Reset token is invalid or expired")
    user = db.get(User, record.user_id)
    if user is None:
        raise AppError("invalid_token", "Reset token is invalid or expired")
    user.password_hash = hash_password(password)
    record.consumed_at = utcnow()
    sessions = db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)))
    redis_tokens_to_drop: list[str] = []
    for session in sessions:
        session.revoked_at = utcnow()
        redis_tokens_to_drop.append(session.session_token_hash)
    from app.core.redis import get_redis

    redis = get_redis()
    for token_hash in redis_tokens_to_drop:
        redis.delete(f"session:{token_hash}")


def verify_email(db: Session, token: str) -> None:
    record = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(token),
            EmailToken.purpose == "email_verification",
        )
    )
    if record is None or record.consumed_at is not None or record.expires_at < utcnow():
        raise AppError("invalid_token", "Verification token is invalid or expired")
    user = db.get(User, record.user_id)
    if user is None:
        raise AppError("invalid_token", "Verification token is invalid or expired")
    user.email_verified_at = utcnow()
    record.consumed_at = utcnow()


def issue_verification(db: Session, user: User) -> str:
    token = _issue_email_token(db, user, "email_verification")
    send_email(
        to_email=user.email,
        subject="Verify your Eventora email",
        body=f"Verify your email: {get_settings().frontend_url}/verify-email?token={token}",
    )
    return token


def list_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    return list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .order_by(UserSession.created_at.desc())
        )
    )


def revoke_session(db: Session, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
    record = db.get(UserSession, session_id)
    if record is None or record.user_id != user_id:
        raise AppError("not_found", "Session not found", 404)
    record.revoked_at = utcnow()
    from app.core.redis import get_redis

    get_redis().delete(f"session:{record.session_token_hash}")


def enroll_mfa(db: Session, user: User) -> tuple[str, str]:
    secret = pyotp.random_base32()
    factor = db.scalar(select(MfaFactor).where(MfaFactor.user_id == user.id, MfaFactor.type == "totp"))
    if factor is None:
        factor = MfaFactor(user_id=user.id, type="totp", secret_encrypted=encrypt_secret(secret))
        db.add(factor)
    else:
        factor.secret_encrypted = encrypt_secret(secret)
        factor.verified_at = None
    db.flush()
    url = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Eventora")
    return secret, url


def verify_mfa(db: Session, user: User, code: str, session_token: str, session: dict) -> None:
    factor = db.scalar(select(MfaFactor).where(MfaFactor.user_id == user.id, MfaFactor.type == "totp"))
    if factor is None:
        raise AppError("mfa_not_enrolled", "MFA is not enrolled")
    totp = pyotp.TOTP(decrypt_secret(factor.secret_encrypted))
    if not totp.verify(code, valid_window=1):
        raise UnauthorizedError("Invalid MFA code")
    factor.verified_at = utcnow()
    user.mfa_enabled = True
    user.last_login_at = utcnow()
    session["mfa_pending"] = False
    save_session(session_token, session)
