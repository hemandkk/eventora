"""Public event content, and the private area reached from a registration link."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError, NotFoundError
from app.models import (
    AttendeeProfile,
    Event,
    EventPhoto,
    FaceMatch,
    FeedbackForm,
    FeedbackResponse,
    PhotoAlbum,
    RegistrationParticipant,
)
from app.modules.payments.router import _owned
from app.modules.program import engagement, faces, gallery, service
from app.modules.program.common import MAX_UPLOAD_BYTES
from app.modules.program.schemas import FaceConsent, FeedbackSubmit

router = APIRouter(prefix="/public", tags=["public-program"])
CACHED = {"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"}
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
SHARED_WITH_ATTENDEES = {"public", "attendees"}


def _public_event(db: Session, slug: str) -> Event:
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if event is None or event.status != "published" or event.visibility not in {"public", "unlisted"}:
        raise NotFoundError("Event not found")
    return event


@router.get("/events/{slug}/images/{kind}/{item_id}")
def public_image(slug: str, kind: str, item_id: UUID, db: Session = Depends(get_db)) -> Response:
    event = _public_event(db, slug)
    data, media = service.get_image(db, event, kind, item_id, published=True)
    return Response(data, media_type=media, headers=CACHED)


@router.get("/events/{slug}/gallery")
def public_gallery(slug: str, db: Session = Depends(get_db)) -> dict:
    event = _public_event(db, slug)
    return {
        "event": {"title": event.title, "slug": event.slug},
        "albums": [
            album | {"photos": gallery.list_photos(db, album["id"])}
            for album in gallery.list_albums(db, event, {"public"})
        ],
    }


@router.get("/events/{slug}/photos/{photo_id}")
def public_photo(
    slug: str, photo_id: UUID, size: str = "thumb", db: Session = Depends(get_db)
) -> Response:
    event = _public_event(db, slug)
    data, _ = gallery.read_photo(
        db, event, photo_id, thumb=size != "full", visibility={"public"}
    )
    # Not cached: hiding an album must take effect straight away.
    return Response(data, media_type="image/jpeg", headers=PRIVATE)


@router.post("/events/{slug}/booths/{booth_code}/visit")
def booth(slug: str, booth_code: str, db: Session = Depends(get_db)) -> dict:
    event = _public_event(db, slug)
    return {
        "event": {"title": event.title, "slug": event.slug},
        "exhibitor": service.visit_booth(db, event, booth_code),
    }


@router.get("/certificates/{serial}")
def verify_certificate(serial: str, db: Session = Depends(get_db)) -> dict:
    return engagement.verify(db, serial)


# Private area. `_owned` checks the registration token sent in a header.


def _participant(db: Session, registration, participant_id: UUID) -> RegistrationParticipant:
    row = db.get(RegistrationParticipant, participant_id)
    if row is None or row.registration_id != registration.id:
        raise NotFoundError("Participant not found")
    return row


@router.get("/registrations/{registration_id}/experience")
def experience(owned=Depends(_owned)) -> dict:
    db, event, registration = owned
    faces.purge_expired(db)
    certificate = engagement.certificate_settings(db, event)
    forms = list(
        db.scalars(
            select(FeedbackForm)
            .where(FeedbackForm.event_id == event.id, FeedbackForm.status == "open")
            .order_by(FeedbackForm.created_at)
        )
    )
    confirmed = registration.status == "confirmed"
    face = faces.settings_for(db, event)
    people = []
    for participant in db.scalars(
        select(RegistrationParticipant)
        .where(RegistrationParticipant.registration_id == registration.id)
        .order_by(RegistrationParticipant.created_at)
    ):
        name = db.scalar(
            select(AttendeeProfile.full_name).where(
                AttendeeProfile.attendee_id == participant.attendee_id
            )
        )
        profile = faces.profile_of(db, participant.attendee_id)
        matches = []
        if profile and confirmed:
            matches = [
                gallery.photo_out(photo) | {"allow_download": allow}
                for photo, allow in db.execute(
                    select(EventPhoto, PhotoAlbum.allow_download)
                    .join(FaceMatch, FaceMatch.photo_id == EventPhoto.id)
                    .join(PhotoAlbum, PhotoAlbum.id == EventPhoto.album_id)
                    .where(
                        FaceMatch.profile_id == profile.id,
                        PhotoAlbum.visibility.in_(SHARED_WITH_ATTENDEES),
                    )
                    .order_by(EventPhoto.created_at)
                )
            ]
        answered = set(
            db.scalars(
                select(FeedbackResponse.form_id).where(
                    FeedbackResponse.participant_id == participant.id
                )
            )
        )
        blocked = engagement.certificate_ineligibility(
            db, certificate, registration, participant.id
        )
        people.append(
            {
                "participant_id": participant.id,
                "name": name,
                "certificate_available": blocked is None,
                "certificate_note": blocked,
                "face_enrolled": profile is not None,
                "face_expires_at": profile.expires_at if profile else None,
                "matches": matches,
                "answered_forms": [item for item in answered],
            }
        )
    albums = []
    if confirmed:
        albums = [
            album | {"photos": gallery.list_photos(db, album["id"])}
            for album in gallery.list_albums(db, event, SHARED_WITH_ATTENDEES)
        ]
    return {
        "confirmed": confirmed,
        "face_matching": face["enabled"] and face["available"] and confirmed,
        "retention_days": face["retention_days"],
        "people": people,
        "albums": albums,
        "forms": [engagement.form_out(row) for row in forms] if confirmed else [],
    }


@router.post("/registrations/{registration_id}/face")
def enrol_face(
    background: BackgroundTasks,
    participant_id: UUID = Form(...),
    confirmed: bool = Form(False),
    file: UploadFile = File(...),
    owned=Depends(_owned),
) -> dict:
    db, event, registration = owned
    if not confirmed:
        raise AppError("consent_required", "Consent is required for face matching", 400)
    consent = FaceConsent(participant_id=participant_id, confirmed=True)
    person = _participant(db, registration, consent.participant_id)
    if registration.status != "confirmed":
        raise AppError("not_confirmed", "The registration is not confirmed yet", 409)
    profile = faces.enrol(db, event, person.attendee_id, file.file.read(MAX_UPLOAD_BYTES + 1))
    # The background job reads with its own session, so the profile must be saved first.
    db.commit()
    background.add_task(faces.match_existing_photos, profile.id)
    return {"status": "enrolled"}


@router.delete("/registrations/{registration_id}/face/{participant_id}")
def withdraw_face(participant_id: UUID, owned=Depends(_owned)) -> dict:
    db, event, registration = owned
    person = _participant(db, registration, participant_id)
    faces.withdraw(db, event, person.attendee_id)
    return {"status": "withdrawn"}


@router.get("/registrations/{registration_id}/photos/{photo_id}")
def attendee_photo(photo_id: UUID, size: str = "thumb", owned=Depends(_owned)) -> Response:
    db, event, registration = owned
    if registration.status != "confirmed":
        raise NotFoundError("Photo not found")
    data, album = gallery.read_photo(
        db, event, photo_id, thumb=size != "full", visibility=SHARED_WITH_ATTENDEES
    )
    if size == "full" and not album.allow_download:
        raise NotFoundError("Downloads are switched off for this album")
    return Response(data, media_type="image/jpeg", headers=PRIVATE)


@router.get("/registrations/{registration_id}/certificates/{participant_id}")
def certificate(participant_id: UUID, owned=Depends(_owned)) -> Response:
    db, event, registration = owned
    data, serial = engagement.certificate_pdf(db, event, registration, participant_id)
    return Response(
        data,
        media_type="application/pdf",
        headers=PRIVATE | {"Content-Disposition": f'attachment; filename="{serial}.pdf"'},
    )


@router.post("/registrations/{registration_id}/feedback/{form_id}")
def feedback(form_id: UUID, payload: FeedbackSubmit, owned=Depends(_owned)) -> dict:
    db, event, registration = owned
    engagement.submit(db, event, registration, form_id, payload.participant_id, payload.answers)
    return {"status": "received"}
