"""Phase 7: program, partners, photography, certificates and feedback."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.payments import TenantMixin


def _ref(target: str, **kwargs):
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kwargs)


class Row(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    pass


class Speaker(Row, Base):
    __tablename__ = "speakers"

    name: Mapped[str] = mapped_column(String(120))
    designation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    links: Mapped[list] = mapped_column(JSONB, default=list)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    image: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(20), nullable=True)


class ProgramSession(Row, Base):
    __tablename__ = "program_sessions"

    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hall: Mapped[str | None] = mapped_column(String(120), nullable=True)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set when attendance is scanned through the access engine.
    access_point_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("access_points.id"), nullable=True
    )


class SessionSpeaker(Row, Base):
    __tablename__ = "session_speakers"
    __table_args__ = (UniqueConstraint("session_id", "speaker_id"),)

    session_id: Mapped[uuid.UUID] = _ref("program_sessions.id")
    speaker_id: Mapped[uuid.UUID] = _ref("speakers.id")


class Sponsor(Row, Base):
    """Sponsors and partners share a shape; `kind` separates them."""

    __tablename__ = "sponsors"

    kind: Mapped[str] = mapped_column(String(20), default="sponsor")
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    website: Mapped[str | None] = mapped_column(String(300), nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    image: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(20), nullable=True)


class Exhibitor(Row, Base):
    __tablename__ = "exhibitors"
    __table_args__ = (UniqueConstraint("booth_code"),)

    name: Mapped[str] = mapped_column(String(120))
    booth: Mapped[str | None] = mapped_column(String(40), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(String(300), nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    staff_limit: Mapped[int] = mapped_column(Integer, default=5)
    booth_code: Mapped[str] = mapped_column(String(24))
    visits: Mapped[int] = mapped_column(Integer, default=0)
    image: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(20), nullable=True)


class ExhibitorStaff(Row, Base):
    """A booth pass. Keyed on the participant so a reissued ticket keeps it."""

    __tablename__ = "exhibitor_staff"
    __table_args__ = (UniqueConstraint("exhibitor_id", "participant_id"),)

    exhibitor_id: Mapped[uuid.UUID] = _ref("exhibitors.id")
    participant_id: Mapped[uuid.UUID] = _ref("registration_participants.id")


class PhotoAlbum(Row, Base):
    __tablename__ = "photo_albums"

    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # draft (team only), attendees (private registration page) or public.
    visibility: Mapped[str] = mapped_column(String(20), default="draft")
    allow_download: Mapped[bool] = mapped_column(Boolean, default=False)
    videos: Mapped[list] = mapped_column(JSONB, default=list)


class EventPhoto(Row, Base):
    __tablename__ = "event_photos"

    album_id: Mapped[uuid.UUID] = _ref("photo_albums.id")
    caption: Mapped[str | None] = mapped_column(String(300), nullable=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    thumbnail: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class FaceProfile(Row, Base):
    """Biometric data of one consenting attendee. Deleted on withdrawal or expiry."""

    __tablename__ = "face_profiles"
    __table_args__ = (UniqueConstraint("attendee_id"),)

    attendee_id: Mapped[uuid.UUID] = _ref("attendees.id")
    embedding: Mapped[str] = mapped_column(Text)  # encrypted
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FaceMatch(Row, Base):
    __tablename__ = "face_matches"
    __table_args__ = (UniqueConstraint("profile_id", "photo_id"),)

    profile_id: Mapped[uuid.UUID] = _ref("face_profiles.id")
    photo_id: Mapped[uuid.UUID] = _ref("event_photos.id")
    score: Mapped[float] = mapped_column(Float)


class CertificateSettings(Row, Base):
    __tablename__ = "certificate_settings"
    __table_args__ = (UniqueConstraint("event_id"),)

    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    signatory: Mapped[str | None] = mapped_column(String(120), nullable=True)
    requirement: Mapped[str] = mapped_column(String(20), default="checked_in")
    released: Mapped[bool] = mapped_column(Boolean, default=False)


class Certificate(Row, Base):
    __tablename__ = "certificates"
    __table_args__ = (UniqueConstraint("participant_id"), UniqueConstraint("serial"))

    participant_id: Mapped[uuid.UUID] = _ref("registration_participants.id")
    serial: Mapped[str] = mapped_column(String(24))
    # The name as printed, so verification matches the document that was issued.
    holder_name: Mapped[str] = mapped_column(String(200))


class FeedbackForm(Row, Base):
    __tablename__ = "feedback_forms"

    title: Mapped[str] = mapped_column(String(160))
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("program_sessions.id", ondelete="SET NULL"), nullable=True
    )
    questions: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default="closed")


class FeedbackResponse(Row, Base):
    __tablename__ = "feedback_responses"
    __table_args__ = (UniqueConstraint("form_id", "participant_id"),)

    form_id: Mapped[uuid.UUID] = _ref("feedback_forms.id")
    participant_id: Mapped[uuid.UUID] = _ref("registration_participants.id")
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)
