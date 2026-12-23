"""One access engine for meals, VIP areas, workshops and other controlled points.

Main-entrance check-in stays in `onsite.service`; both write to `access_scans` and both
lock the participant row first, so scans of one person are always handled one at a time.
"""

import uuid
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_token, utcnow
from app.models import (
    AccessCounter,
    AccessEntitlement,
    AccessPoint,
    AccessReversal,
    AccessRule,
    AccessScan,
    AttendeeCredential,
    Event,
    Registration,
    RegistrationPackage,
    RegistrationParticipant,
    Ticket,
    User,
)
from app.modules.access_control.schemas import CounterWrite, OverrideWrite, PointWrite
from app.modules.audit.service import write_audit
from app.modules.onsite import service as onsite
from app.modules.tickets import service as tickets


def _tenant(event: Event) -> dict:
    return {"organization_id": event.organization_id, "event_id": event.id}


def _audit(db: Session, event: Event, actor: User, action: str, kind: str, resource_id, **data):
    write_audit(
        db,
        action=action,
        resource_type=kind,
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(resource_id),
        metadata=data or None,
    )


# Configuration


def get_point(db: Session, event: Event, point_id: uuid.UUID) -> AccessPoint:
    point = db.get(AccessPoint, point_id)
    if point is None or point.event_id != event.id:
        raise NotFoundError("Access point not found")
    return point


def get_counter(db: Session, point: AccessPoint, counter_id: uuid.UUID) -> AccessCounter:
    counter = db.get(AccessCounter, counter_id)
    if counter is None or counter.access_point_id != point.id:
        raise NotFoundError("Counter not found")
    return counter


def serialize_point(db: Session, point: AccessPoint) -> dict:
    rules = db.scalars(select(AccessRule).where(AccessRule.access_point_id == point.id))
    counters = db.scalars(
        select(AccessCounter)
        .where(AccessCounter.access_point_id == point.id)
        .order_by(AccessCounter.name)
    )
    return {
        "id": point.id,
        "name": point.name,
        "kind": point.kind,
        "location": point.location,
        "opens_at": point.opens_at,
        "closes_at": point.closes_at,
        "capacity": point.capacity,
        "status": point.status,
        "rules": [{"package_id": item.package_id, "uses": item.uses} for item in rules],
        "counters": [
            {"id": item.id, "name": item.name, "status": item.status} for item in counters
        ],
    }


def list_points(db: Session, event: Event) -> list[dict]:
    rows = db.scalars(
        select(AccessPoint)
        .where(AccessPoint.event_id == event.id)
        .order_by(AccessPoint.opens_at.asc().nulls_first(), AccessPoint.name)
    )
    return [serialize_point(db, row) for row in rows]


def save_point(
    db: Session, event: Event, payload: PointWrite, actor: User, point_id: uuid.UUID | None = None
) -> dict:
    point = get_point(db, event, point_id) if point_id else None
    name = payload.name.strip()
    clash = db.scalar(
        select(AccessPoint.id).where(
            AccessPoint.event_id == event.id, func.lower(AccessPoint.name) == name.lower()
        )
    )
    if clash and clash != point_id:
        raise ConflictError("An access point with this name already exists")
    if point is None:
        point = AccessPoint(**_tenant(event))
        db.add(point)
    for field in ("kind", "location", "opens_at", "closes_at", "capacity", "status"):
        setattr(point, field, getattr(payload, field))
    point.name = name
    db.flush()

    wanted = {rule.package_id: rule.uses for rule in payload.rules}
    for package_id in wanted:
        package = db.get(RegistrationPackage, package_id)
        if package is None or package.event_id != event.id:
            raise NotFoundError("Package not found")
    for rule in list(db.scalars(select(AccessRule).where(AccessRule.access_point_id == point.id))):
        db.delete(rule)
    db.flush()
    for package_id, uses in wanted.items():
        db.add(AccessRule(**_tenant(event), access_point_id=point.id,
                          package_id=package_id, uses=uses))
    _audit(db, event, actor, "access_point.save", "access_point", point.id)
    db.flush()
    return serialize_point(db, point)


def save_counter(
    db: Session,
    event: Event,
    point_id: uuid.UUID,
    payload: CounterWrite,
    actor: User,
    counter_id: uuid.UUID | None = None,
) -> dict:
    point = get_point(db, event, point_id)
    counter = get_counter(db, point, counter_id) if counter_id else None
    name = payload.name.strip()
    clash = db.scalar(
        select(AccessCounter.id).where(
            AccessCounter.access_point_id == point.id,
            func.lower(AccessCounter.name) == name.lower(),
        )
    )
    if clash and clash != counter_id:
        raise ConflictError("This access point already has a counter with that name")
    if counter is None:
        counter = AccessCounter(**_tenant(event), access_point_id=point.id)
        db.add(counter)
    counter.name = name
    counter.status = payload.status
    db.flush()
    _audit(db, event, actor, "access_counter.save", "access_counter", counter.id)
    return serialize_point(db, point)


def _entitlement(db: Session, point_id: uuid.UUID, participant_id: uuid.UUID):
    return db.scalar(
        select(AccessEntitlement)
        .where(
            AccessEntitlement.access_point_id == point_id,
            AccessEntitlement.participant_id == participant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _lock_participant(db: Session, participant_id: uuid.UUID) -> None:
    db.execute(
        select(RegistrationParticipant.id)
        .where(RegistrationParticipant.id == participant_id)
        .with_for_update()
    )


def set_override(
    db: Session, event: Event, point_id: uuid.UUID, payload: OverrideWrite, actor: User
) -> dict:
    point = get_point(db, event, point_id)
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.event_id == event.id,
            Ticket.ticket_code == payload.ticket_code.strip().upper(),
        )
    )
    if ticket is None:
        raise NotFoundError("Ticket not found")
    _lock_participant(db, ticket.participant_id)
    row = _entitlement(db, point.id, ticket.participant_id)
    if row is None:
        row = AccessEntitlement(
            **_tenant(event),
            access_point_id=point.id,
            participant_id=ticket.participant_id,
            attendee_id=ticket.attendee_id,
            used=0,
        )
        db.add(row)
    row.override_uses = payload.uses
    row.override_reason = payload.reason if payload.uses is not None else None
    db.flush()
    _audit(db, event, actor, "access.override", "access_point", point.id,
           ticket=ticket.ticket_code, uses=payload.uses, reason=payload.reason)
    db.flush()
    return {"ticket_code": ticket.ticket_code, "uses": row.override_uses, "used": row.used}


# Scanning


def _rule_uses(db: Session, point_id: uuid.UUID, package_id: uuid.UUID) -> int | None:
    return db.scalar(
        select(AccessRule.uses).where(
            AccessRule.access_point_id == point_id, AccessRule.package_id == package_id
        )
    )


def _total_used(db: Session, point_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.coalesce(func.sum(AccessEntitlement.used), 0)).where(
            AccessEntitlement.access_point_id == point_id
        )
    )


def _evaluate(
    db: Session, point: AccessPoint, ticket: Ticket, usable: bool
) -> tuple[str, str | None, AccessEntitlement | None, int]:
    """Decide a scan. Returns result, reason, the consumption row and the allowed uses."""
    if ticket.status != "active" or not usable:
        return "revoked", "This ticket was revoked or replaced", None, 0
    registration = db.get(Registration, ticket.registration_id)
    if registration.status != "confirmed":
        reason = f"Registration is {registration.status.replace('_', ' ')}"
        return "not_eligible", reason, None, 0
    if point.status != "active":
        return "not_eligible", f"{point.name} is closed", None, 0
    now = utcnow()
    if (point.opens_at and now < point.opens_at) or (point.closes_at and now >= point.closes_at):
        return "outside_time", f"{point.name} is not open at this time", None, 0
    row = _entitlement(db, point.id, ticket.participant_id)
    allowed = row.override_uses if row and row.override_uses is not None else None
    if allowed is None:
        allowed = _rule_uses(db, point.id, ticket.package_id) or 0
    if allowed == 0:
        return "not_eligible", f"Not included for {point.name}", row, 0
    used = row.used if row else 0
    if used >= allowed:
        return "already_used", f"Used {used} of {allowed} at {point.name}", row, allowed
    if point.capacity is not None and _total_used(db, point.id) >= point.capacity:
        return "capacity_full", f"{point.name} has reached its limit", row, allowed
    return "granted", None, row, allowed


def scan(
    db: Session,
    event: Event,
    point_id: uuid.UUID,
    code: str,
    key: str,
    *,
    staff_user_id: uuid.UUID,
    counter_id: uuid.UUID | None = None,
    device_id: uuid.UUID | None = None,
) -> dict:
    point = get_point(db, event, point_id)
    counter = get_counter(db, point, counter_id) if counter_id else None
    if counter and counter.status != "active":
        raise ConflictError("This counter is switched off")
    ticket, method, usable = onsite.resolve(db, event, code)
    if ticket:
        _lock_participant(db, ticket.participant_id)
        db.refresh(ticket)
    if point.capacity is not None:
        # The limit is shared by everyone, so scans at a capped point queue here.
        db.execute(select(AccessPoint.id).where(AccessPoint.id == point.id).with_for_update())

    earlier = db.scalar(
        select(AccessScan).where(AccessScan.event_id == event.id, AccessScan.idempotency_key == key)
    )
    if earlier:
        same_ticket = earlier.ticket_id == (ticket.id if ticket else None)
        if not same_ticket or earlier.access_point_id != point.id:
            raise ConflictError("This scan key was already used for another scan")
        return serialize_scan(db, earlier)

    row, allowed = None, 0
    if ticket is None:
        result, reason = "invalid", "No ticket for this event matches the code"
    else:
        result, reason, row, allowed = _evaluate(db, point, ticket, usable)
    if result == "granted":
        if row is None:
            row = AccessEntitlement(
                **_tenant(event),
                access_point_id=point.id,
                participant_id=ticket.participant_id,
                attendee_id=ticket.attendee_id,
                used=0,
            )
            db.add(row)
        row.used += 1
    record = AccessScan(
        **_tenant(event),
        attendee_id=ticket.attendee_id if ticket else None,
        ticket_id=ticket.id if ticket else None,
        staff_user_id=staff_user_id,
        station=counter.name if counter else point.name,
        method=method,
        result=result,
        denial_reason=reason,
        idempotency_key=key,
        scanned_at=utcnow(),
        access_point_id=point.id,
        counter_id=counter.id if counter else None,
        device_id=device_id,
    )
    db.add(record)
    db.flush()
    remaining = max(allowed - (row.used if row else 0), 0) if allowed else None
    return serialize_scan(db, record) | {"remaining_uses": remaining}


def serialize_scan(db: Session, record: AccessScan) -> dict:
    point = db.get(AccessPoint, record.access_point_id) if record.access_point_id else None
    reversed_ = db.scalar(select(AccessReversal.id).where(AccessReversal.scan_id == record.id))
    return onsite.serialize_scan(db, record) | {
        "access_point_name": point.name if point else None,
        "reversed": bool(reversed_),
        "remaining_uses": None,
    }


def log_unverified(
    db: Session,
    event: Event,
    items,
    *,
    staff_user_id: uuid.UUID,
    station: str,
    point_id: uuid.UUID | None = None,
    counter_id: uuid.UUID | None = None,
    device_id: uuid.UUID | None = None,
) -> list[dict]:
    """Record scans taken without a connection. Nothing is ever granted or consumed."""
    point = get_point(db, event, point_id) if point_id else None
    counter = get_counter(db, point, counter_id) if point and counter_id else None
    results = []
    for item in items:
        record = db.scalar(
            select(AccessScan).where(
                AccessScan.event_id == event.id,
                AccessScan.idempotency_key == item.idempotency_key,
            )
        )
        if record is None:
            ticket, method, _ = onsite.resolve(db, event, item.code)
            record = AccessScan(
                **_tenant(event),
                attendee_id=ticket.attendee_id if ticket else None,
                ticket_id=ticket.id if ticket else None,
                staff_user_id=staff_user_id,
                station=counter.name if counter else point.name if point else station,
                method=method,
                result="not_verified",
                denial_reason="Scanned without a connection; nothing was granted",
                idempotency_key=item.idempotency_key,
                scanned_at=utcnow(),
                captured_at=item.captured_at,
                access_point_id=point.id if point else None,
                counter_id=counter.id if counter else None,
                device_id=device_id,
            )
            db.add(record)
            db.flush()
        # A key already on record means the server decided before the connection dropped.
        results.append({"idempotency_key": item.idempotency_key, "result": record.result})
    return results


def reverse(db: Session, event: Event, scan_id: uuid.UUID, reason: str, actor: User) -> dict:
    record = db.get(AccessScan, scan_id)
    if record is None or record.event_id != event.id or record.access_point_id is None:
        raise NotFoundError("Scan not found")
    if record.result != "granted":
        raise ConflictError("Only a granted scan can be reversed")
    ticket = db.get(Ticket, record.ticket_id)
    _lock_participant(db, ticket.participant_id)
    if not db.scalar(select(AccessReversal.id).where(AccessReversal.scan_id == record.id)):
        row = _entitlement(db, record.access_point_id, ticket.participant_id)
        row.used = max(row.used - 1, 0)
        db.add(AccessReversal(**_tenant(event), scan_id=record.id,
                              reversed_by=actor.id, reason=reason))
        _audit(db, event, actor, "access.reverse", "access_scan", record.id, reason=reason)
        db.flush()
    return serialize_scan(db, record)


# RFID cards


def _normalise_uid(uid: str) -> str:
    return "".join(char for char in uid.upper() if char.isalnum())


def assign_card(db: Session, event: Event, ticket_id: uuid.UUID, uid: str, actor: User) -> None:
    ticket = tickets.get_ticket(db, event, ticket_id)
    if ticket.status != "active":
        raise ConflictError("Cards can only be linked to an active ticket")
    token_hash = hash_token(onsite.card_token(event, _normalise_uid(uid)))
    _lock_participant(db, ticket.participant_id)
    existing = db.scalar(
        select(AttendeeCredential)
        .where(AttendeeCredential.token_hash == token_hash)
        .with_for_update()
    )
    if existing and existing.status == "active":
        if existing.ticket_id == ticket.id:
            return
        raise ConflictError("This card is already linked to another attendee")
    if existing:
        db.delete(existing)
    # One working card per ticket: linking a new one retires the old.
    for old in db.scalars(
        select(AttendeeCredential).where(
            AttendeeCredential.ticket_id == ticket.id,
            AttendeeCredential.credential_type == "rfid",
            AttendeeCredential.status == "active",
        )
    ):
        old.status = "revoked"
        old.revoked_at = utcnow()
    db.flush()
    db.add(
        AttendeeCredential(
            **_tenant(event),
            attendee_id=ticket.attendee_id,
            ticket_id=ticket.id,
            credential_type="rfid",
            token_hash=token_hash,
            status="active",
            issued_at=utcnow(),
        )
    )
    _audit(db, event, actor, "credential.rfid.assign", "ticket", ticket.id)
    db.flush()


# Live counts


def live(db: Session, event: Event) -> list[dict]:
    holders = db.execute(
        select(Ticket.participant_id, Ticket.package_id)
        .join(Registration, Registration.id == Ticket.registration_id)
        .where(
            Ticket.event_id == event.id,
            Ticket.status == "active",
            Registration.status == "confirmed",
        )
    ).all()
    package_names = dict(
        db.execute(
            select(RegistrationPackage.id, RegistrationPackage.name).where(
                RegistrationPackage.event_id == event.id
            )
        ).all()
    )
    package_of = dict(holders)
    points = db.scalars(
        select(AccessPoint).where(AccessPoint.event_id == event.id).order_by(AccessPoint.name)
    )
    output = []
    for point in points:
        rules = dict(
            db.execute(
                select(AccessRule.package_id, AccessRule.uses).where(
                    AccessRule.access_point_id == point.id
                )
            ).all()
        )
        rows = {
            row.participant_id: row
            for row in db.scalars(
                select(AccessEntitlement).where(AccessEntitlement.access_point_id == point.id)
            )
        }
        eligible, allowance, used_eligible = 0, 0, 0
        for participant_id, package_id in holders:
            row = rows.get(participant_id)
            allowed = (
                row.override_uses
                if row and row.override_uses is not None
                else rules.get(package_id, 0)
            )
            if allowed:
                eligible += 1
                allowance += allowed
                used_eligible += min(row.used, allowed) if row else 0
        by_package = Counter()
        for row in rows.values():
            if row.used:
                name = package_names.get(package_of.get(row.participant_id), "No active ticket")
                by_package[name] += row.used
        results = dict(
            db.execute(
                select(AccessScan.result, func.count())
                .where(AccessScan.access_point_id == point.id)
                .group_by(AccessScan.result)
            ).all()
        )
        granted = (
            select(AccessScan)
            .where(
                AccessScan.access_point_id == point.id,
                AccessScan.result == "granted",
                ~select(AccessReversal.id).where(AccessReversal.scan_id == AccessScan.id).exists(),
            )
            .subquery()
        )
        hour = func.date_trunc("hour", granted.c.scanned_at)
        recent = db.scalars(
            select(AccessScan)
            .where(AccessScan.access_point_id == point.id)
            .order_by(AccessScan.scanned_at.desc())
            .limit(8)
        )
        total = sum(row.used for row in rows.values())
        output.append(
            {
                "id": point.id,
                "name": point.name,
                "kind": point.kind,
                "capacity": point.capacity,
                "used": total,
                "people": sum(1 for row in rows.values() if row.used),
                "eligible": eligible,
                "remaining": max(allowance - used_eligible, 0),
                "duplicates": results.get("already_used", 0),
                "denied": sum(
                    count for result, count in results.items()
                    if result not in {"granted", "not_verified"}
                ),
                "unverified": results.get("not_verified", 0),
                "counters": [
                    {"name": name, "count": count}
                    for name, count in db.execute(
                        select(granted.c.station, func.count())
                        .group_by(granted.c.station)
                        .order_by(granted.c.station)
                    )
                ],
                "packages": [
                    {"name": name, "count": count} for name, count in sorted(by_package.items())
                ],
                "hourly": [
                    {"hour": at, "count": count}
                    for at, count in db.execute(
                        select(hour, func.count()).group_by(hour).order_by(hour)
                    )
                ],
                "recent": [serialize_scan(db, item) for item in recent],
            }
        )
    return output
