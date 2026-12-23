import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.slugs import slugify
from app.models import (
    Event,
    EventBranding,
    EventSettings,
    MicrositePage,
    MicrositeSection,
    MicrositeTheme,
    User,
)
from app.modules.audit.service import write_audit
from app.modules.microsites.schemas import PageCreate, PageUpdate, SectionsReplace
from app.modules.microsites.themes import GLOBAL_THEMES, SECTION_TYPES, default_section_content
from app.modules.program import service as program


def seed_themes(db: Session) -> dict[str, MicrositeTheme]:
    existing = {
        theme.code: theme
        for theme in db.scalars(select(MicrositeTheme).where(MicrositeTheme.scope == "global"))
    }
    for item in GLOBAL_THEMES:
        theme = existing.get(item["code"])
        if theme is None:
            theme = MicrositeTheme(
                scope="global",
                code=item["code"],
                name=item["name"],
                description=item["description"],
                layout=item["layout"],
                is_system=True,
            )
            db.add(theme)
            existing[item["code"]] = theme
        else:
            theme.name = item["name"]
            theme.description = item["description"]
            theme.layout = item["layout"]
    db.flush()
    return existing


def list_themes(db: Session) -> list[MicrositeTheme]:
    return list(db.scalars(select(MicrositeTheme).where(MicrositeTheme.scope == "global").order_by(MicrositeTheme.name)))


def get_theme_by_code(db: Session, code: str) -> MicrositeTheme | None:
    return db.scalar(select(MicrositeTheme).where(MicrositeTheme.scope == "global", MicrositeTheme.code == code))


def ensure_event_foundation(db: Session, event: Event, theme_code: str = "atelier") -> None:
    seed_themes(db)
    settings = db.scalar(select(EventSettings).where(EventSettings.event_id == event.id))
    if settings is None:
        db.add(
            EventSettings(
                organization_id=event.organization_id,
                event_id=event.id,
                registration_open=False,
                approval_required=False,
                config={},
            )
        )
    branding = db.scalar(select(EventBranding).where(EventBranding.event_id == event.id))
    if branding is None:
        apply_theme(db, event, theme_code)
    page = db.scalar(select(MicrositePage).where(MicrositePage.event_id == event.id, MicrositePage.slug == "home"))
    if page is None:
        page = MicrositePage(
            organization_id=event.organization_id,
            event_id=event.id,
            slug="home",
            title="Home",
            status="draft",
            sort_order=0,
            seo_title=event.title,
            seo_description=event.description,
            robots_index=True,
        )
        db.add(page)
        db.flush()
        for index, section_type in enumerate(SECTION_TYPES):
            db.add(
                MicrositeSection(
                    organization_id=event.organization_id,
                    event_id=event.id,
                    page_id=page.id,
                    section_type=section_type,
                    sort_order=index,
                    content=default_section_content(section_type, event.title, event.venue, event.location),
                    is_visible=section_type not in {"speakers", "agenda", "sponsors", "partners", "gallery", "faqs"},
                )
            )
    db.flush()


def apply_theme(db: Session, event: Event, theme_code: str) -> EventBranding:
    theme = get_theme_by_code(db, theme_code)
    if theme is None:
        raise NotFoundError("Theme not found")
    branding = db.scalar(select(EventBranding).where(EventBranding.event_id == event.id))
    layout = theme.layout or {}
    values = {
        "theme_id": theme.id,
        "primary_color": layout.get("primary_color", "#1B3A4B"),
        "secondary_color": layout.get("secondary_color", "#C4A46B"),
        "accent_color": layout.get("accent_color", "#E8D7B0"),
        "background_color": layout.get("background_color", "#F7F1E8"),
        "text_color": layout.get("text_color", "#1A1714"),
        "heading_font": layout.get("heading_font", "Fraunces"),
        "body_font": layout.get("body_font", "Source Sans 3"),
    }
    if branding is None:
        branding = EventBranding(organization_id=event.organization_id, event_id=event.id, **values)
        db.add(branding)
    else:
        for key, value in values.items():
            setattr(branding, key, value)
    db.flush()
    return branding


def get_settings(db: Session, event: Event) -> EventSettings:
    ensure_event_foundation(db, event)
    settings = db.scalar(select(EventSettings).where(EventSettings.event_id == event.id))
    if settings is None:
        raise NotFoundError("Event settings not found")
    return settings


def get_branding(db: Session, event: Event) -> EventBranding:
    ensure_event_foundation(db, event)
    branding = db.scalar(select(EventBranding).where(EventBranding.event_id == event.id))
    if branding is None:
        raise NotFoundError("Event branding not found")
    return branding


def branding_public(db: Session, branding: EventBranding) -> dict:
    theme = db.get(MicrositeTheme, branding.theme_id) if branding.theme_id else None
    return {
        "event_id": branding.event_id,
        "theme_id": branding.theme_id,
        "theme_code": theme.code if theme else None,
        "primary_color": branding.primary_color,
        "secondary_color": branding.secondary_color,
        "accent_color": branding.accent_color,
        "background_color": branding.background_color,
        "text_color": branding.text_color,
        "heading_font": branding.heading_font,
        "body_font": branding.body_font,
        "logo_url": branding.logo_url,
        "banner_url": branding.banner_url,
        "thumbnail_url": branding.thumbnail_url,
        "favicon_url": branding.favicon_url,
    }


def list_pages(db: Session, event: Event) -> list[dict]:
    ensure_event_foundation(db, event)
    pages = list(
        db.scalars(
            select(MicrositePage).where(MicrositePage.event_id == event.id).order_by(MicrositePage.sort_order)
        )
    )
    return [page_public(db, page) for page in pages]


def page_public(db: Session, page: MicrositePage, visible_only: bool = False) -> dict:
    stmt = select(MicrositeSection).where(MicrositeSection.page_id == page.id).order_by(MicrositeSection.sort_order)
    sections = list(db.scalars(stmt))
    if visible_only:
        sections = [section for section in sections if section.is_visible]
    return {
        "id": page.id,
        "slug": page.slug,
        "title": page.title,
        "status": page.status,
        "sort_order": page.sort_order,
        "seo_title": page.seo_title,
        "seo_description": page.seo_description,
        "seo_image_url": page.seo_image_url,
        "canonical_url": page.canonical_url,
        "robots_index": page.robots_index,
        "sections": [
            {
                "id": section.id,
                "section_type": section.section_type,
                "sort_order": section.sort_order,
                "content": section.content,
                "is_visible": section.is_visible,
            }
            for section in sections
        ],
    }


def get_page(db: Session, event: Event, page_id: uuid.UUID) -> MicrositePage:
    page = db.get(MicrositePage, page_id)
    if page is None or page.event_id != event.id:
        raise NotFoundError("Page not found")
    return page


def create_page(db: Session, event: Event, payload: PageCreate, actor: User) -> MicrositePage:
    slug = slugify(payload.slug or payload.title)
    existing = db.scalar(select(MicrositePage).where(MicrositePage.event_id == event.id, MicrositePage.slug == slug))
    if existing:
        raise ConflictError("A page with this slug already exists")
    count = len(list(db.scalars(select(MicrositePage).where(MicrositePage.event_id == event.id))))
    page = MicrositePage(
        organization_id=event.organization_id,
        event_id=event.id,
        slug=slug,
        title=payload.title,
        status="draft",
        sort_order=count,
        seo_title=payload.title,
        robots_index=True,
    )
    db.add(page)
    db.flush()
    write_audit(
        db,
        action="microsite.page.create",
        resource_type="microsite_page",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(page.id),
    )
    return page


def update_page(db: Session, event: Event, page: MicrositePage, payload: PageUpdate, actor: User) -> MicrositePage:
    data = payload.model_dump(exclude_unset=True)
    if data.get("slug"):
        slug = slugify(data["slug"])
        clash = db.scalar(
            select(MicrositePage).where(
                MicrositePage.event_id == event.id, MicrositePage.slug == slug, MicrositePage.id != page.id
            )
        )
        if clash:
            raise ConflictError("A page with this slug already exists")
        data["slug"] = slug
    for key, value in data.items():
        setattr(page, key, value)
    write_audit(
        db,
        action="microsite.page.update",
        resource_type="microsite_page",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(page.id),
    )
    db.flush()
    return page


def replace_sections(db: Session, event: Event, page: MicrositePage, payload: SectionsReplace, actor: User) -> dict:
    for section in payload.sections:
        if section.section_type not in SECTION_TYPES:
            raise AppError("invalid_section", f"Unsupported section type: {section.section_type}", 400)
    existing = {
        section.id: section
        for section in db.scalars(select(MicrositeSection).where(MicrositeSection.page_id == page.id))
    }
    keep_ids: set[uuid.UUID] = set()
    for item in payload.sections:
        if item.id and item.id in existing:
            section = existing[item.id]
            section.section_type = item.section_type
            section.sort_order = item.sort_order
            section.content = item.content
            section.is_visible = item.is_visible
            keep_ids.add(section.id)
        else:
            section = MicrositeSection(
                organization_id=event.organization_id,
                event_id=event.id,
                page_id=page.id,
                section_type=item.section_type,
                sort_order=item.sort_order,
                content=item.content,
                is_visible=item.is_visible,
            )
            db.add(section)
            db.flush()
            keep_ids.add(section.id)
    for section_id, section in existing.items():
        if section_id not in keep_ids:
            db.delete(section)
    write_audit(
        db,
        action="microsite.sections.update",
        resource_type="microsite_page",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(page.id),
    )
    db.flush()
    return page_public(db, page)


def public_event_payload(db: Session, slug: str, page_slug: str = "home") -> dict:
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if event is None or event.status != "published" or event.visibility not in {"public", "unlisted"}:
        raise NotFoundError("Event not found")
    ensure_event_foundation(db, event)
    page = db.scalar(select(MicrositePage).where(MicrositePage.event_id == event.id, MicrositePage.slug == page_slug))
    if page is None:
        raise NotFoundError("Page not found")
    branding = get_branding(db, event)
    pages = list(
        db.scalars(select(MicrositePage).where(MicrositePage.event_id == event.id).order_by(MicrositePage.sort_order))
    )
    indexable = event.visibility == "public" and page.robots_index
    return {
        "program": program.public_program(db, event),
        "event": {
            "title": event.title,
            "slug": event.slug,
            "timezone": event.timezone,
            "starts_at": event.starts_at,
            "ends_at": event.ends_at,
            "venue": event.venue,
            "location": event.location,
            "description": event.description,
            "visibility": event.visibility,
            "public_path": f"/e/{event.slug}",
        },
        "branding": branding_public(db, branding),
        "page": page_public(db, page, visible_only=True),
        "pages": [{"slug": item.slug, "title": item.title} for item in pages],
        "seo": {
            "title": page.seo_title or event.title,
            "description": page.seo_description or event.description,
            "image_url": page.seo_image_url or branding.thumbnail_url or branding.banner_url,
            "canonical_url": page.canonical_url or f"/e/{event.slug}",
            "robots_index": indexable,
        },
    }


def public_sitemap(db: Session) -> list[dict]:
    events = list(
        db.scalars(
            select(Event).where(
                Event.deleted_at.is_(None),
                Event.status == "published",
                Event.visibility == "public",
            )
        )
    )
    items = []
    for event in events:
        ensure_event_foundation(db, event)
        pages = list(db.scalars(select(MicrositePage).where(MicrositePage.event_id == event.id)))
        for page in pages:
            if page.robots_index:
                path = f"/e/{event.slug}" if page.slug == "home" else f"/e/{event.slug}/{page.slug}"
                items.append({"path": path, "slug": event.slug, "page": page.slug})
    return items
