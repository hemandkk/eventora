from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    slug: str | None = None
    timezone: str = "Asia/Kolkata"
    description: str | None = None


class EventPublic(BaseModel):
    id: UUID
    organization_id: UUID
    title: str
    slug: str
    timezone: str
    status: str
    visibility: str
    description: str | None
    created_at: datetime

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
