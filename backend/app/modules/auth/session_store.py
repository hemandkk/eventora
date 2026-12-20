import json
import uuid
from typing import Any

from app.core.config import get_settings
from app.core.redis import get_redis
from app.core.security import generate_token, hash_token


def _session_key(token_hash: str) -> str:
    return f"session:{token_hash}"


def create_session_payload(user_id: uuid.UUID, *, mfa_pending: bool = False) -> tuple[str, dict[str, Any]]:
    token = generate_token()
    payload = {
        "user_id": str(user_id),
        "csrf": generate_token(),
        "mfa_pending": mfa_pending,
        "workspace": None,
    }
    ttl = get_settings().session_ttl_seconds
    get_redis().setex(_session_key(hash_token(token)), ttl, json.dumps(payload))
    return token, payload


def get_session(token: str) -> dict[str, Any] | None:
    raw = get_redis().get(_session_key(hash_token(token)))
    if not raw:
        return None
    return json.loads(raw)


def save_session(token: str, payload: dict[str, Any]) -> None:
    ttl = get_settings().session_ttl_seconds
    get_redis().setex(_session_key(hash_token(token)), ttl, json.dumps(payload))


def delete_session(token: str) -> None:
    get_redis().delete(_session_key(hash_token(token)))


def login_attempt_key(email: str) -> str:
    return f"login:attempts:{email.lower()}"


def increment_login_attempts(email: str) -> int:
    redis = get_redis()
    key = login_attempt_key(email)
    attempts = redis.incr(key)
    if attempts == 1:
        redis.expire(key, get_settings().login_lockout_seconds)
    return int(attempts)


def clear_login_attempts(email: str) -> None:
    get_redis().delete(login_attempt_key(email))


def login_attempts(email: str) -> int:
    value = get_redis().get(login_attempt_key(email))
    return int(value) if value else 0
