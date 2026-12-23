import io
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.models import Event, User
from app.modules.audit.service import write_audit

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000


def tenant(event: Event) -> dict:
    return {"organization_id": event.organization_id, "event_id": event.id}


def owned(db: Session, event: Event, model, item_id: uuid.UUID, label: str):
    row = db.get(model, item_id)
    if row is None or row.event_id != event.id:
        raise NotFoundError(f"{label} not found")
    return row


def audit(db: Session, event: Event, actor: User, action: str, kind: str, resource_id, **data):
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


def open_image(data: bytes) -> Image.Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError("file_too_large", "Images must be 10 MB or smaller", 400)
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise AppError("invalid_image", "Use a JPEG, PNG or WebP image", 400)
        if image.width * image.height > MAX_PIXELS:
            raise AppError("invalid_image", "The image has too many pixels", 400)
        return ImageOps.exif_transpose(image)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError("invalid_image", "The image could not be read", 400) from exc


def encode(image: Image.Image, size: int, fmt: str = "JPEG") -> bytes:
    """Resize and re-encode, which also drops EXIF data such as GPS position."""
    copy = image.convert("RGB" if fmt == "JPEG" else "RGBA")
    copy.thumbnail((size, size))
    buffer = io.BytesIO()
    copy.save(buffer, fmt, **({"quality": 85} if fmt == "JPEG" else {}))
    return buffer.getvalue()
