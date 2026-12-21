from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class AttendeeCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    company: str | None = None
    designation: str | None = None
    country: str | None = None
    photo_key: str | None = None
    custom_attributes: dict = {}


class AttendeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    company: str | None = None
    designation: str | None = None
    country: str | None = None
    photo_key: str | None = None
    custom_attributes: dict | None = None
    status: str | None = None


class AttendeePublic(BaseModel):
    id: UUID
    event_id: UUID
    attendee_code: str
    status: str
    merged_into_attendee_id: UUID | None
    full_name: str
    email: str | None
    phone: str | None
    company: str | None
    designation: str | None
    country: str | None
    photo_key: str | None
    custom_attributes: dict
    created_at: datetime


class NoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class NotePublic(BaseModel):
    id: UUID
    body: str
    created_by: UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConsentUpdate(BaseModel):
    consent_type: str
    granted: bool
    source: str | None = "admin"
    policy_version: str | None = "1"


class ConsentPublic(BaseModel):
    consent_type: str
    granted: bool
    granted_at: datetime | None
    withdrawn_at: datetime | None
    source: str | None
    policy_version: str | None

    model_config = {"from_attributes": True}


class MatchPublic(BaseModel):
    id: UUID
    left_attendee_id: UUID
    right_attendee_id: UUID
    signals: dict
    score: int
    status: str
    left_name: str | None = None
    right_name: str | None = None


class MatchDecision(BaseModel):
    action: str
    target_attendee_id: UUID | None = None
    reason: str | None = None


class MergeRequest(BaseModel):
    source_attendee_id: UUID
    target_attendee_id: UUID
    reason: str | None = None
