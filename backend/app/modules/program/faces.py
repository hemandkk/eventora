"""Consent-based face matching, run entirely on this server.

Only consenting attendees have stored face data. Faces found in event photos are
compared against those people and then discarded, so nothing biometric is kept
about anyone who did not opt in. Matching never controls admission.
"""

import io
import json
import logging
import threading
import uuid
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.core.rls import set_rls_bypass
from app.core.security import decrypt_secret, encrypt_secret, utcnow
from app.models import (
    AttendeeConsent,
    Event,
    EventPhoto,
    EventSettings,
    FaceMatch,
    FaceProfile,
)

logger = logging.getLogger(__name__)

DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"
# OpenCV suggests 0.363 for SFace cosine similarity; slightly stricter to avoid wrong matches.
THRESHOLD = 0.40
CONSENT = "biometric"
POLICY_VERSION = "face-1"

# OpenCV networks are not safe to call from several threads at once.
_lock = threading.Lock()


def available() -> bool:
    folder = Path(get_settings().face_model_dir)
    return (folder / DETECTOR).is_file() and (folder / RECOGNIZER).is_file()


@lru_cache(maxsize=1)
def _models():
    import cv2

    folder = Path(get_settings().face_model_dir)
    detector = cv2.FaceDetectorYN.create(str(folder / DETECTOR), "", (320, 320), 0.8)
    recognizer = cv2.FaceRecognizerSF.create(str(folder / RECOGNIZER), "")
    return detector, recognizer


def embed(data: bytes) -> list[list[float]]:
    """One normalised vector per face found in the image."""
    if not available():
        raise AppError("face_matching_unavailable", "Face matching is not set up", 503)
    import cv2
    import numpy as np

    picture = Image.open(io.BytesIO(data)).convert("RGB")
    picture.thumbnail((1600, 1600))
    pixels = cv2.cvtColor(np.array(picture), cv2.COLOR_RGB2BGR)
    with _lock:
        detector, recognizer = _models()
        detector.setInputSize((pixels.shape[1], pixels.shape[0]))
        _, faces = detector.detect(pixels)
        vectors = []
        for face in faces if faces is not None else []:
            feature = recognizer.feature(recognizer.alignCrop(pixels, face)).flatten()
            length = float(np.linalg.norm(feature))
            if length:
                vectors.append((feature / length).tolist())
    return vectors


def similarity(first: list[float], second: list[float]) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


# Settings


def settings_for(db: Session, event: Event) -> dict:
    row = db.scalar(select(EventSettings).where(EventSettings.event_id == event.id))
    value = (row.config or {}).get("face_matching", {}) if row else {}
    return {
        "enabled": bool(value.get("enabled")),
        "retention_days": int(value.get("retention_days", 30)),
        "available": available(),
    }


def save_settings(db: Session, event: Event, enabled: bool, retention_days: int) -> dict:
    from app.modules.microsites.service import get_settings as event_settings

    if enabled and not available():
        raise AppError("face_matching_unavailable", "The face models are not installed", 409)
    row = event_settings(db, event)
    row.config = (row.config or {}) | {
        "face_matching": {"enabled": enabled, "retention_days": retention_days}
    }
    if not enabled:
        _erase(db, select(FaceProfile).where(FaceProfile.event_id == event.id))
    else:
        for profile in db.scalars(select(FaceProfile).where(FaceProfile.event_id == event.id)):
            profile.expires_at = _expiry(event, retention_days)
    db.flush()
    purge_expired(db)
    return settings_for(db, event)


def _expiry(event: Event, retention_days: int):
    return max(event.ends_at or utcnow(), utcnow()) + timedelta(days=retention_days)


# Profiles


def _erase(db: Session, query) -> None:
    for profile in list(db.scalars(query)):
        db.execute(delete(FaceMatch).where(FaceMatch.profile_id == profile.id))
        db.delete(profile)
    db.flush()


def purge_expired(db: Session) -> None:
    _erase(db, select(FaceProfile).where(FaceProfile.expires_at <= utcnow()))


def profile_of(db: Session, attendee_id: uuid.UUID) -> FaceProfile | None:
    return db.scalar(
        select(FaceProfile).where(
            FaceProfile.attendee_id == attendee_id, FaceProfile.expires_at > utcnow()
        )
    )


def _consent(db: Session, event: Event, attendee_id: uuid.UUID, granted: bool) -> None:
    row = db.scalar(
        select(AttendeeConsent).where(
            AttendeeConsent.attendee_id == attendee_id, AttendeeConsent.consent_type == CONSENT
        )
    )
    if row is None:
        row = AttendeeConsent(
            organization_id=event.organization_id,
            event_id=event.id,
            attendee_id=attendee_id,
            consent_type=CONSENT,
        )
        db.add(row)
    row.granted = granted
    row.source = "registration_page"
    row.policy_version = POLICY_VERSION
    if granted:
        row.granted_at, row.withdrawn_at = utcnow(), None
    else:
        row.withdrawn_at = utcnow()


def enrol(db: Session, event: Event, attendee_id: uuid.UUID, selfie: bytes) -> FaceProfile:
    purge_expired(db)
    config = settings_for(db, event)
    if not config["enabled"]:
        raise AppError("face_matching_off", "Face matching is not offered for this event", 409)
    vectors = embed(selfie)
    if len(vectors) != 1:
        raise AppError(
            "face_not_clear",
            "Use a photo showing exactly one face: yours, looking at the camera",
            400,
        )
    # Replacing a selfie discards the matches made from the old one. The selfie is not kept.
    _erase(db, select(FaceProfile).where(FaceProfile.attendee_id == attendee_id))
    profile = FaceProfile(
        organization_id=event.organization_id,
        event_id=event.id,
        attendee_id=attendee_id,
        embedding=encrypt_secret(json.dumps(vectors[0])),
        expires_at=_expiry(event, config["retention_days"]),
    )
    db.add(profile)
    _consent(db, event, attendee_id, True)
    db.flush()
    return profile


def withdraw(db: Session, event: Event, attendee_id: uuid.UUID) -> None:
    _erase(db, select(FaceProfile).where(FaceProfile.attendee_id == attendee_id))
    _consent(db, event, attendee_id, False)
    db.flush()


# Matching


def _match(db: Session, photo: EventPhoto, vectors, profiles: list[FaceProfile]) -> None:
    for profile in profiles:
        stored = json.loads(decrypt_secret(profile.embedding))
        score = max((similarity(stored, vector) for vector in vectors), default=0.0)
        if score < THRESHOLD:
            continue
        exists = db.scalar(
            select(FaceMatch.id).where(
                FaceMatch.profile_id == profile.id, FaceMatch.photo_id == photo.id
            )
        )
        if not exists:
            db.add(
                FaceMatch(
                    organization_id=photo.organization_id,
                    event_id=photo.event_id,
                    profile_id=profile.id,
                    photo_id=photo.id,
                    score=score,
                )
            )


def match_new_photo(db: Session, event: Event, photo: EventPhoto) -> None:
    """Called at upload. Does nothing unless someone has opted in."""
    if not (settings_for(db, event)["enabled"] and available()):
        return
    profiles = list(
        db.scalars(
            select(FaceProfile).where(
                FaceProfile.event_id == event.id, FaceProfile.expires_at > utcnow()
            )
        )
    )
    if profiles:
        _match(db, photo, embed(photo.image), profiles)
        db.flush()


def match_existing_photos(profile_id: uuid.UUID) -> None:
    """Background job after consent: look for the new person in earlier photos."""
    db = SessionLocal()
    try:
        set_rls_bypass(db, True)
        profile = db.get(FaceProfile, profile_id)
        if profile is None:
            return
        photo_ids = list(
            db.scalars(select(EventPhoto.id).where(EventPhoto.event_id == profile.event_id))
        )
        for photo_id in photo_ids:
            # Lock the profile so a withdrawal cannot be overtaken by this job.
            set_rls_bypass(db, True)
            profile = db.scalar(
                select(FaceProfile).where(FaceProfile.id == profile_id).with_for_update()
            )
            photo = db.get(EventPhoto, photo_id)
            if profile is None:
                return
            if photo is not None:
                _match(db, photo, embed(photo.image), [profile])
            db.commit()
    except Exception:
        logger.exception("Face matching failed for profile %s", profile_id)
        db.rollback()
    finally:
        db.close()
