from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    slug: str | None = None
    timezone: str = "Asia/Kolkata"
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = None
    location: str | None = None
    category: str | None = None
    event_type: str | None = None
    visibility: str = "private"
    theme_code: str = "atelier"
    admin_email: EmailStr | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    slug: str | None = None
    timezone: str | None = None
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = None
    location: str | None = None
    category: str | None = None
    event_type: str | None = None
    visibility: str | None = None


class EventPublic(BaseModel):
    id: UUID
    organization_id: UUID
    title: str
    slug: str
    timezone: str
    status: str
    visibility: str
    description: str | None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = None
    location: str | None = None
    category: str | None = None
    event_type: str | None = None
    published_at: datetime | None = None
    public_path: str | None = None
    created_at: datetime
    admin_invitation_token: str | None = None

    model_config = {"from_attributes": True}


class EventMemberCreate(BaseModel):
    email: str
    role_code: str = "event_admin"


class EventMemberPublic(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    full_name: str
    status: str
    roles: list[str]


class EventRoleAssign(BaseModel):
    role_code: str


class EventSettingsPublic(BaseModel):
    event_id: UUID
    registration_open: bool
    approval_required: bool
    contact_email: str | None
    contact_phone: str | None
    config: dict

    model_config = {"from_attributes": True}


class EventSettingsUpdate(BaseModel):
    registration_open: bool | None = None
    approval_required: bool | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    config: dict | None = None


class EventBrandingPublic(BaseModel):
    event_id: UUID
    theme_id: UUID | None
    theme_code: str | None = None
    primary_color: str
    secondary_color: str
    accent_color: str
    background_color: str
    text_color: str
    heading_font: str
    body_font: str
    logo_url: str | None
    banner_url: str | None
    thumbnail_url: str | None
    favicon_url: str | None

    model_config = {"from_attributes": True}


class EventBrandingUpdate(BaseModel):
    theme_code: str | None = None
    primary_color: str | None = None
    secondary_color: str | None = None
    accent_color: str | None = None
    background_color: str | None = None
    text_color: str | None = None
    heading_font: str | None = None
    body_font: str | None = None
    logo_url: str | None = None
    banner_url: str | None = None
    thumbnail_url: str | None = None
    favicon_url: str | None = None
