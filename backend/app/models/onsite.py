import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.payments import TenantMixin


class AccessScan(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """Append-only record of every check-in attempt."""

    __tablename__ = "access_scans"
    __table_args__ = (
        UniqueConstraint("event_id", "idempotency_key"),
        Index("ix_access_scans_event_time", "event_id", "scanned_at"),
    )

    attendee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("attendees.id"), nullable=True, index=True
    )
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    staff_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    station: Mapped[str] = mapped_column(String(80))
    method: Mapped[str] = mapped_column(String(20))
    result: Mapped[str] = mapped_column(String(30))
    denial_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # All null for main-entrance check-in done by signed-in staff.
    access_point_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("access_points.id"), nullable=True, index=True
    )
    counter_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("access_counters.id"), nullable=True
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scanner_devices.id"), nullable=True, index=True
    )
    # Set when the code was read without a connection and reported later.
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CheckIn(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "check_ins"
    __table_args__ = (
        # Keyed on the participant so a reissued ticket cannot be used for a second entry.
        Index(
            "uq_check_ins_active_participant",
            "participant_id",
            unique=True,
            postgresql_where=text("undone_at IS NULL"),
        ),
    )

    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("registration_participants.id"), index=True
    )
    attendee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendees.id"), index=True)
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"))
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("access_scans.id"))
    station: Mapped[str] = mapped_column(String(80))
    checked_in_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    undone_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    undo_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class BadgeTemplate(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """One row per saved version; the highest version is current."""

    __tablename__ = "badge_templates"
    __table_args__ = (UniqueConstraint("event_id", "version_number"),)

    version_number: Mapped[int] = mapped_column(Integer, default=1)
    layout: Mapped[dict] = mapped_column(JSONB, default=dict)


class PrintedBadge(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "printed_badges"

    attendee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendees.id"), index=True)
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"), index=True)
    template_version: Mapped[int] = mapped_column(Integer)
    printed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))


class AttendeePhoto(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "attendee_photos"
    __table_args__ = (UniqueConstraint("attendee_id"),)

    attendee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendees.id"), index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
