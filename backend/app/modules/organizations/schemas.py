from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = None
    description: str | None = None
    contact_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    country: str | None = None
    website: str | None = None
    tax_info: str | None = None
    owner_email: EmailStr
    owner_name: str = Field(min_length=2, max_length=200)


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    contact_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    country: str | None = None
    website: str | None = None
    tax_info: str | None = None
    status: str | None = None


class OrganizationPublic(BaseModel):
    id: UUID
    name: str
    slug: str
    description: str | None
    contact_name: str | None
    email: str | None
    phone: str | None
    address: str | None
    country: str | None
    website: str | None
    tax_info: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MemberPublic(BaseModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    full_name: str
    status: str
    roles: list[str]


class InvitationCreate(BaseModel):
    email: EmailStr
    role_code: str
    event_id: UUID | None = None


class InvitationPublic(BaseModel):
    id: UUID
    email: EmailStr
    status: str
    expires_at: datetime
    organization_id: UUID
    event_id: UUID | None
    dev_token: str | None = None

    model_config = {"from_attributes": True}


class InvitationAccept(BaseModel):
    token: str
    full_name: str | None = None
    password: str | None = Field(default=None, min_length=8)


class RoleCreate(BaseModel):
    name: str
    code: str
    permission_codes: list[str]


class RolePublic(BaseModel):
    id: UUID
    code: str
    name: str
    scope: str
    is_system: bool
    is_custom: bool
    permission_codes: list[str] = []

    model_config = {"from_attributes": True}


class RoleAssignRequest(BaseModel):
    role_code: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
