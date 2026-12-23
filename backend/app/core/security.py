import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    secret = get_settings().app_secret_key.encode()
    return hmac.new(secret, token.encode(), hashlib.sha256).hexdigest()


def derive_token(purpose: str, identifier: object) -> str:
    """Opaque token recomputable from a record ID, so the raw value is never stored."""
    secret = get_settings().app_secret_key.encode()
    digest = hmac.new(secret, f"{purpose}:{identifier}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def utcnow() -> datetime:
    return datetime.now(UTC)


def expires_in(hours: int = 0, minutes: int = 0, seconds: int = 0) -> datetime:
    return utcnow() + timedelta(hours=hours, minutes=minutes, seconds=seconds)


def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.mfa_encryption_key.strip()
    if not key:
        digest = hashlib.sha256(settings.app_secret_key.encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt secret") from exc
