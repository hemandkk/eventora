import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.payments import TenantMixin


class AccessPoint(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """A place or meal sitting that attendees are scanned into."""

    __tablename__ = "access_points"
    __table_args__ = (UniqueConstraint("event_id", "name"),)

    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Total uses the point can grant, for example plates prepared. Null is unlimited.
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")


class AccessRule(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "access_rules"
    __table_args__ = (UniqueConstraint("access_point_id", "package_id"),)

    access_point_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("access_points.id"), index=True)
    package_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registration_packages.id"))
    uses: Mapped[int] = mapped_column(Integer, default=1)


class AccessCounter(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "access_counters"
    __table_args__ = (UniqueConstraint("access_point_id", "name"),)

    access_point_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("access_points.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="active")


class AccessEntitlement(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """One person's consumption at one access point, shared by all of its counters.

    Keyed on the participant so that a reissued ticket does not reset the count.
    """

    __tablename__ = "access_entitlements"
    __table_args__ = (UniqueConstraint("access_point_id", "participant_id"),)

    access_point_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("access_points.id"), index=True)
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("registration_participants.id"), index=True
    )
    attendee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendees.id"), index=True)
    used: Mapped[int] = mapped_column(Integer, default=0)
    # Replaces the package rule for this person; 0 blocks them.
    override_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class AccessReversal(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """Returns a consumed use. Kept apart so that scan rows stay append-only."""

    __tablename__ = "access_reversals"
    __table_args__ = (UniqueConstraint("scan_id"),)

    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("access_scans.id"))
    reversed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)


class ScannerDevice(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "scanner_devices"

    name: Mapped[str] = mapped_column(String(80))
    # Null means the device does main-entrance check-in.
    access_point_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("access_points.id"), nullable=True
    )
    counter_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("access_counters.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), default="active")
    pairing_code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    pairing_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Staff member who enrolled the device; recorded on its scans.
    enrolled_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
