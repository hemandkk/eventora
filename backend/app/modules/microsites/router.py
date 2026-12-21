from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.modules.microsites import service
from app.modules.microsites.schemas import (
    PageCreate,
    PagePublic,
    PageUpdate,
    SectionsReplace,
    ThemePublic,
)
from app.modules.rbac.service import require_event_permission

router = APIRouter(tags=["microsites"])


@router.get("/microsite-themes", response_model=list[ThemePublic])
def themes(auth: AuthContext = Depends(get_current_auth)) -> list:
    service.seed_themes(auth.db)
    return service.list_themes(auth.db)


@router.get("/events/{event_id}/microsite", response_model=list[PagePublic])
def microsite(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "microsite.view")
    return service.list_pages(auth.db, event)


@router.post("/events/{event_id}/microsite/pages", response_model=PagePublic, dependencies=[Depends(require_csrf)])
def create_page(event_id: UUID, payload: PageCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "microsite.manage")
    page = service.create_page(auth.db, event, payload, auth.user)
    return service.page_public(auth.db, page)


@router.patch(
    "/events/{event_id}/microsite/pages/{page_id}",
    response_model=PagePublic,
    dependencies=[Depends(require_csrf)],
)
def update_page(
    event_id: UUID, page_id: UUID, payload: PageUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "microsite.manage")
    page = service.get_page(auth.db, event, page_id)
    service.update_page(auth.db, event, page, payload, auth.user)
    return service.page_public(auth.db, page)


@router.put(
    "/events/{event_id}/microsite/pages/{page_id}/sections",
    response_model=PagePublic,
    dependencies=[Depends(require_csrf)],
)
def replace_sections(
    event_id: UUID, page_id: UUID, payload: SectionsReplace, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "microsite.manage")
    page = service.get_page(auth.db, event, page_id)
    return service.replace_sections(auth.db, event, page, payload, auth.user)


@router.get("/public/events/{slug}")
def public_event(slug: str, db: Session = Depends(get_db)) -> dict:
    return service.public_event_payload(db, slug)


@router.get("/public/events/{slug}/pages/{page_slug}")
def public_event_page(slug: str, page_slug: str, db: Session = Depends(get_db)) -> dict:
    return service.public_event_payload(db, slug, page_slug)


@router.get("/public/sitemap")
def public_sitemap(db: Session = Depends(get_db)) -> dict:
    return {"items": service.public_sitemap(db)}
