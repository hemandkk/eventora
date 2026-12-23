"""Scanner device enrolment: a one-time pairing code is exchanged for a short-lived token."""

import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError, UnauthorizedError
from app.core.security import expires_in, generate_token, hash_token, utcnow
from app.models import AccessCounter, AccessPoint, Event, ScannerDevice, User
from app.modules.access_control import service
from app.modules.access_control.schemas import DeviceCreate
from app.modules.audit.service import write_audit

PAIRING_MINUTES = 10
TOKEN_HOURS = 24
# No 0/O or 1/I, so a code can be read out loud.
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _audit(db: Session, event: Event, actor: User, action: str, device: ScannerDevice) -> None:
    write_audit(
        db,
        action=action,
        resource_type="scanner_device",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(device.id),
    )


def serialize(db: Session, device: ScannerDevice) -> dict:
    point = db.get(AccessPoint, device.access_point_id) if device.access_point_id else None
    counter = db.get(AccessCounter, device.counter_id) if device.counter_id else None
    now = utcnow()
    if device.status != "active":
        state = "revoked"
    elif device.token_hash and device.token_expires_at > now:
        state = "paired"
    elif device.pairing_code_hash and device.pairing_expires_at > now:
        state = "waiting"
    else:
        state = "expired"
    return {
        "id": device.id,
        "name": device.name,
        "access_point_id": device.access_point_id,
        "access_point_name": point.name if point else None,
        "counter_name": counter.name if counter else None,
        "state": state,
        "last_seen_at": device.last_seen_at,
    }


def _new_code(device: ScannerDevice, actor: User) -> str:
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    device.pairing_code_hash = hash_token(f"pair:{code}")
    device.pairing_expires_at = expires_in(minutes=PAIRING_MINUTES)
    device.token_hash = None
    device.token_expires_at = None
    device.status = "active"
    device.enrolled_by = actor.id
    return code


def list_devices(db: Session, event: Event) -> list[dict]:
    rows = db.scalars(
        select(ScannerDevice)
        .where(ScannerDevice.event_id == event.id)
        .order_by(ScannerDevice.name)
    )
    return [serialize(db, row) for row in rows]


def get_device(db: Session, event: Event, device_id: uuid.UUID) -> ScannerDevice:
    device = db.get(ScannerDevice, device_id)
    if device is None or device.event_id != event.id:
        raise NotFoundError("Scanner not found")
    return device


def create_device(db: Session, event: Event, payload: DeviceCreate, actor: User) -> dict:
    if payload.access_point_id:
        point = service.get_point(db, event, payload.access_point_id)
        if payload.counter_id:
            service.get_counter(db, point, payload.counter_id)
    elif payload.counter_id:
        raise AppError("invalid_counter", "Choose the access point of this counter", 400)
    device = ScannerDevice(
        organization_id=event.organization_id,
        event_id=event.id,
        name=payload.name.strip(),
        access_point_id=payload.access_point_id,
        counter_id=payload.counter_id,
    )
    code = _new_code(device, actor)
    db.add(device)
    db.flush()
    _audit(db, event, actor, "scanner.create", device)
    return serialize(db, device) | {"pairing_code": code}


def renew_code(db: Session, event: Event, device_id: uuid.UUID, actor: User) -> dict:
    device = get_device(db, event, device_id)
    code = _new_code(device, actor)
    db.flush()
    _audit(db, event, actor, "scanner.renew", device)
    return serialize(db, device) | {"pairing_code": code}


def revoke(db: Session, event: Event, device_id: uuid.UUID, actor: User) -> dict:
    device = get_device(db, event, device_id)
    device.status = "revoked"
    device.pairing_code_hash = None
    device.token_hash = None
    db.flush()
    _audit(db, event, actor, "scanner.revoke", device)
    return serialize(db, device)


def profile(db: Session, device: ScannerDevice) -> dict:
    event = db.get(Event, device.event_id)
    return serialize(db, device) | {
        "event_name": event.title,
        "expires_at": device.token_expires_at,
    }


def pair(db: Session, code: str) -> dict:
    device = db.scalar(
        select(ScannerDevice)
        .where(ScannerDevice.pairing_code_hash == hash_token(f"pair:{code.strip().upper()}"))
        .with_for_update()
    )
    if device is None or device.status != "active" or device.pairing_expires_at <= utcnow():
        raise AppError("invalid_code", "That pairing code is wrong or has expired", 400)
    token = generate_token()
    device.token_hash = hash_token(token)
    device.token_expires_at = expires_in(hours=TOKEN_HOURS)
    device.pairing_code_hash = None
    device.last_seen_at = utcnow()
    db.flush()
    return profile(db, device) | {"token": token}


def authenticate(db: Session, header: str | None) -> ScannerDevice:
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise UnauthorizedError("This scanner is not paired")
    device = db.scalar(select(ScannerDevice).where(ScannerDevice.token_hash == hash_token(token)))
    if device is None or device.status != "active" or device.token_expires_at <= utcnow():
        raise UnauthorizedError("This scanner is no longer paired")
    device.last_seen_at = utcnow()
    return device
