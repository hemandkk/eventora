import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Event, EventPhoto, PhotoAlbum, User
from app.modules.program import faces
from app.modules.program.common import audit, encode, open_image, owned, tenant
from app.modules.program.schemas import AlbumWrite


def album_out(db: Session, row: PhotoAlbum) -> dict:
    count = db.scalar(select(func.count()).where(EventPhoto.album_id == row.id))
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "visibility": row.visibility,
        "allow_download": row.allow_download,
        "videos": row.videos,
        "photo_count": count,
    }


def photo_out(row: EventPhoto, user_id: uuid.UUID | None = None) -> dict:
    return {
        "id": row.id,
        "caption": row.caption,
        "width": row.width,
        "height": row.height,
        "mine": row.uploaded_by == user_id,
    }


def list_albums(db: Session, event: Event, visibility: set[str] | None = None) -> list[dict]:
    query = select(PhotoAlbum).where(PhotoAlbum.event_id == event.id)
    if visibility:
        query = query.where(PhotoAlbum.visibility.in_(visibility))
    return [album_out(db, row) for row in db.scalars(query.order_by(PhotoAlbum.created_at))]


def list_photos(db: Session, album_id: uuid.UUID, user_id: uuid.UUID | None = None) -> list[dict]:
    rows = db.scalars(
        select(EventPhoto)
        .where(EventPhoto.album_id == album_id)
        .order_by(EventPhoto.created_at, EventPhoto.id)
    )
    return [photo_out(row, user_id) for row in rows]


def save_album(
    db: Session, event: Event, payload: AlbumWrite, actor: User, album_id: uuid.UUID | None = None
) -> dict:
    row = (
        owned(db, event, PhotoAlbum, album_id, "Album")
        if album_id
        else PhotoAlbum(**tenant(event))
    )
    for key, value in payload.model_dump(mode="json").items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit(db, event, actor, "album.save", "photo_album", row.id, visibility=row.visibility)
    return album_out(db, row)


def add_photo(
    db: Session, event: Event, album_id: uuid.UUID, data: bytes, caption: str, actor: User
) -> dict:
    album = owned(db, event, PhotoAlbum, album_id, "Album")
    image = open_image(data)
    full = encode(image, 2048)
    width, height = image.size
    photo = EventPhoto(
        **tenant(event),
        album_id=album.id,
        caption=caption.strip()[:300] or None,
        width=width,
        height=height,
        uploaded_by=actor.id,
        image=full,
        thumbnail=encode(image, 420),
    )
    db.add(photo)
    db.flush()
    faces.match_new_photo(db, event, photo)
    audit(db, event, actor, "photo.upload", "event_photo", photo.id)
    return photo_out(photo, actor.id)


def delete_photo(
    db: Session, event: Event, photo_id: uuid.UUID, actor: User, can_manage: bool
) -> None:
    photo = owned(db, event, EventPhoto, photo_id, "Photo")
    if not can_manage and photo.uploaded_by != actor.id:
        raise ForbiddenError("You can only delete your own photos")
    audit(db, event, actor, "photo.delete", "event_photo", photo.id)
    db.delete(photo)
    db.flush()


def delete_album(db: Session, event: Event, album_id: uuid.UUID, actor: User) -> None:
    album = owned(db, event, PhotoAlbum, album_id, "Album")
    audit(db, event, actor, "album.delete", "photo_album", album.id)
    db.delete(album)
    db.flush()


def read_photo(
    db: Session,
    event: Event,
    photo_id: uuid.UUID,
    *,
    thumb: bool,
    visibility: set[str] | None = None,
) -> tuple[bytes, PhotoAlbum]:
    photo = owned(db, event, EventPhoto, photo_id, "Photo")
    album = db.get(PhotoAlbum, photo.album_id)
    if visibility and album.visibility not in visibility:
        raise NotFoundError("Photo not found")
    return (photo.thumbnail if thumb else photo.image), album
