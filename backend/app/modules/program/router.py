"""Planner endpoints for Phase 7."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Event, Exhibitor, ProgramSession, Speaker, Sponsor
from app.modules.program import engagement, faces, gallery, service
from app.modules.program.common import MAX_UPLOAD_BYTES, audit
from app.modules.program.schemas import (
    AlbumWrite,
    CertificateWrite,
    ExhibitorWrite,
    FaceSettings,
    FeedbackWrite,
    PassWrite,
    SessionWrite,
    SpeakerWrite,
    SponsorWrite,
)
from app.modules.rbac.service import require_event_permission, user_event_permissions

router = APIRouter(prefix="/events/{event_id}", tags=["program"])
csrf = [Depends(require_csrf)]
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}

DELETABLE = {
    "speakers": (Speaker, "program.manage"),
    "sessions": (ProgramSession, "program.manage"),
    "sponsors": (Sponsor, "partner.manage"),
    "exhibitors": (Exhibitor, "partner.manage"),
}


def _event(auth: AuthContext, event_id: UUID, permission: str) -> Event:
    return require_event_permission(auth.db, auth.user_id, event_id, permission)


def _permissions(auth: AuthContext, event: Event) -> set[str]:
    return set(user_event_permissions(auth.db, auth.user_id, event.organization_id, event.id))


# Program and partners


@router.get("/program")
def program(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "event.view")
    return {
        "speakers": [
            service.speaker_out(row) for row in service.list_speakers(auth.db, event)
        ],
        "sessions": service.list_sessions(auth.db, event),
        "can_manage": "program.manage" in _permissions(auth, event),
    }


@router.get("/partners")
def partners(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "event.view")
    manage = "partner.manage" in _permissions(auth, event)
    out = service.exhibitor_admin if manage else lambda _, row: service.exhibitor_out(row)
    return {
        "sponsors": [service.sponsor_out(row) for row in service.list_sponsors(auth.db, event)],
        "exhibitors": [out(auth.db, row) for row in service.list_exhibitors(auth.db, event)],
        "slug": event.slug,
        "can_manage": manage,
    }


@router.post("/speakers", dependencies=csrf)
def create_speaker(
    event_id: UUID, payload: SpeakerWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "program.manage")
    return service.save_speaker(auth.db, event, payload, auth.user)


@router.put("/speakers/{item_id}", dependencies=csrf)
def update_speaker(
    event_id: UUID,
    item_id: UUID,
    payload: SpeakerWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "program.manage")
    return service.save_speaker(auth.db, event, payload, auth.user, item_id)


@router.post("/sessions", dependencies=csrf)
def create_session(
    event_id: UUID, payload: SessionWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "program.manage")
    return service.save_session(auth.db, event, payload, auth.user)


@router.put("/sessions/{item_id}", dependencies=csrf)
def update_session(
    event_id: UUID,
    item_id: UUID,
    payload: SessionWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "program.manage")
    return service.save_session(auth.db, event, payload, auth.user, item_id)


@router.post("/sponsors", dependencies=csrf)
def create_sponsor(
    event_id: UUID, payload: SponsorWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    return service.save_sponsor(auth.db, event, payload, auth.user)


@router.put("/sponsors/{item_id}", dependencies=csrf)
def update_sponsor(
    event_id: UUID,
    item_id: UUID,
    payload: SponsorWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    return service.save_sponsor(auth.db, event, payload, auth.user, item_id)


@router.post("/exhibitors", dependencies=csrf)
def create_exhibitor(
    event_id: UUID, payload: ExhibitorWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    return service.save_exhibitor(auth.db, event, payload, auth.user)


@router.put("/exhibitors/{item_id}", dependencies=csrf)
def update_exhibitor(
    event_id: UUID,
    item_id: UUID,
    payload: ExhibitorWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    return service.save_exhibitor(auth.db, event, payload, auth.user, item_id)


@router.post("/exhibitors/{item_id}/passes", dependencies=csrf)
def add_pass(
    event_id: UUID, item_id: UUID, payload: PassWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    return service.add_pass(auth.db, event, item_id, payload.ticket_code, auth.user)


@router.delete("/exhibitor-passes/{pass_id}", dependencies=csrf)
def remove_pass(
    event_id: UUID, pass_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "partner.manage")
    service.remove_pass(auth.db, event, pass_id, auth.user)
    return {"status": "removed"}


@router.delete("/program-items/{kind}/{item_id}", dependencies=csrf)
def delete_item(
    event_id: UUID, kind: str, item_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    if kind not in DELETABLE:
        raise NotFoundError("Item not found")
    model, permission = DELETABLE[kind]
    event = _event(auth, event_id, permission)
    service.delete_item(auth.db, event, model, item_id, auth.user)
    return {"status": "deleted"}


@router.put("/images/{kind}/{item_id}", dependencies=csrf)
async def upload_image(
    event_id: UUID,
    kind: str,
    item_id: UUID,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    if kind not in service.IMAGE_MODELS:
        raise NotFoundError("Item not found")
    event = _event(auth, event_id, DELETABLE[kind][1])
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    service.set_image(auth.db, event, kind, item_id, data)
    return {"status": "saved"}


@router.get("/images/{kind}/{item_id}")
def image(
    event_id: UUID, kind: str, item_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> Response:
    event = _event(auth, event_id, "event.view")
    data, media = service.get_image(auth.db, event, kind, item_id, published=False)
    return Response(data, media_type=media, headers=PRIVATE)


# Gallery


def _gallery_event(auth: AuthContext, event_id: UUID) -> tuple[Event, set[str]]:
    event = _event(auth, event_id, "event.view")
    granted = _permissions(auth, event)
    if not granted & {"photo.upload", "photo.manage"}:
        raise ForbiddenError("You do not have access to the gallery")
    return event, granted


@router.get("/albums")
def albums(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event, granted = _gallery_event(auth, event_id)
    return {
        "albums": gallery.list_albums(auth.db, event),
        "can_manage": "photo.manage" in granted,
        "can_upload": "photo.upload" in granted,
        "face_matching": faces.settings_for(auth.db, event),
    }


@router.post("/albums", dependencies=csrf)
def create_album(
    event_id: UUID, payload: AlbumWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "photo.manage")
    return gallery.save_album(auth.db, event, payload, auth.user)


@router.put("/albums/{album_id}", dependencies=csrf)
def update_album(
    event_id: UUID,
    album_id: UUID,
    payload: AlbumWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "photo.manage")
    return gallery.save_album(auth.db, event, payload, auth.user, album_id)


@router.delete("/albums/{album_id}", dependencies=csrf)
def delete_album(
    event_id: UUID, album_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "photo.manage")
    gallery.delete_album(auth.db, event, album_id, auth.user)
    return {"status": "deleted"}


@router.get("/albums/{album_id}/photos")
def photos(event_id: UUID, album_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list:
    event, _ = _gallery_event(auth, event_id)
    if album_id not in {item["id"] for item in gallery.list_albums(auth.db, event)}:
        raise NotFoundError("Album not found")
    return gallery.list_photos(auth.db, album_id, auth.user_id)


# Sync on purpose: resizing and face matching would otherwise block the event loop.
@router.post("/albums/{album_id}/photos", dependencies=csrf)
def upload_photo(
    event_id: UUID,
    album_id: UUID,
    file: UploadFile = File(...),
    caption: str = Form(""),
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "photo.upload")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    return gallery.add_photo(auth.db, event, album_id, data, caption, auth.user)


@router.delete("/photos/{photo_id}", dependencies=csrf)
def delete_photo(
    event_id: UUID, photo_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event, granted = _gallery_event(auth, event_id)
    gallery.delete_photo(auth.db, event, photo_id, auth.user, "photo.manage" in granted)
    return {"status": "deleted"}


@router.get("/photos/{photo_id}")
def photo(
    event_id: UUID,
    photo_id: UUID,
    size: str = "thumb",
    auth: AuthContext = Depends(get_current_auth),
) -> Response:
    event, _ = _gallery_event(auth, event_id)
    data, _album = gallery.read_photo(auth.db, event, photo_id, thumb=size != "full")
    return Response(data, media_type="image/jpeg", headers=PRIVATE)


@router.put("/face-matching", dependencies=csrf)
def face_settings(
    event_id: UUID, payload: FaceSettings, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "photo.manage")
    result = faces.save_settings(auth.db, event, payload.enabled, payload.retention_days)
    audit(auth.db, event, auth.user, "face_matching.settings", "event", event.id,
          enabled=payload.enabled, retention_days=payload.retention_days)
    return result


# Certificates and feedback


@router.get("/certificates")
def certificates(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = _event(auth, event_id, "certificate.manage")
    return {
        "settings": engagement.certificate_settings(auth.db, event),
        "issued": engagement.issued_count(auth.db, event),
    }


@router.put("/certificates", dependencies=csrf)
def save_certificates(
    event_id: UUID, payload: CertificateWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "certificate.manage")
    return engagement.save_certificate_settings(auth.db, event, payload, auth.user)


@router.get("/feedback-forms")
def feedback_forms(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list:
    return engagement.list_forms(auth.db, _event(auth, event_id, "feedback.manage"))


@router.post("/feedback-forms", dependencies=csrf)
def create_form(
    event_id: UUID, payload: FeedbackWrite, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "feedback.manage")
    return engagement.save_form(auth.db, event, payload, auth.user)


@router.put("/feedback-forms/{form_id}", dependencies=csrf)
def update_form(
    event_id: UUID,
    form_id: UUID,
    payload: FeedbackWrite,
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    event = _event(auth, event_id, "feedback.manage")
    return engagement.save_form(auth.db, event, payload, auth.user, form_id)


@router.delete("/feedback-forms/{form_id}", dependencies=csrf)
def delete_form(
    event_id: UUID, form_id: UUID, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = _event(auth, event_id, "feedback.manage")
    engagement.delete_form(auth.db, event, form_id, auth.user)
    return {"status": "deleted"}
