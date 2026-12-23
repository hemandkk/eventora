from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class PackageCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    package_type: str = "free"
    price: Decimal = Decimal(0)
    currency: str = "INR"
    quantity: int | None = None
    companion_limit: int = 0
    min_group_size: int = 1
    max_group_size: int = 1
    visibility: str = "public"
    status: str = "active"
    entitlements: list[str] = ["admission"]


class PackageUpdate(BaseModel):
    name: str | None = None
    package_type: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    quantity: int | None = None
    companion_limit: int | None = None
    min_group_size: int | None = None
    max_group_size: int | None = None
    visibility: str | None = None
    status: str | None = None
    entitlements: list[str] | None = None
    ticket_template_id: UUID | None = None


class PackagePublic(BaseModel):
    id: UUID
    event_id: UUID
    name: str
    package_type: str
    price: Decimal
    currency: str
    quantity: int | None
    sold_count: int
    companion_limit: int
    min_group_size: int
    max_group_size: int
    visibility: str
    status: str
    entitlements: list[str] = []
    ticket_template_id: UUID | None = None


class FormFieldWrite(BaseModel):
    field_key: str
    field_type: str
    label: str
    required: bool = False
    validation: dict = {}
    conditions: dict = {}
    options: list[str] = []
    sort_order: int = 0
    package_id: UUID | None = None
    applies_to: str = "both"


class FormDraftUpdate(BaseModel):
    name: str | None = None
    fields: list[FormFieldWrite]


class FormFieldPublic(BaseModel):
    id: UUID
    field_key: str
    field_type: str
    label: str
    required: bool
    validation: dict
    conditions: dict
    options: list
    sort_order: int
    package_id: UUID | None
    applies_to: str


class FormPublic(BaseModel):
    id: UUID
    event_id: UUID
    name: str
    current_version_id: UUID | None
    version_number: int | None = None
    published_at: datetime | None = None
    fields: list[FormFieldPublic] = []


class PersonInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    company: str | None = None
    designation: str | None = None
    country: str | None = None
    answers: dict = {}
    external_attendee_id: str | None = None


class RegistrationCreate(BaseModel):
    package_id: UUID
    primary: PersonInput
    companions: list[PersonInput] = []
    registration_type: str = "online"
    complimentary: bool = False
    external_registration_id: str | None = None
    source: str = "eventora"


class RegistrationStatusUpdate(BaseModel):
    status: str
    note: str | None = None


class RegistrationPublic(BaseModel):
    id: UUID
    event_id: UUID
    registration_code: str
    package_id: UUID
    primary_attendee_id: UUID
    registration_type: str
    status: str
    payment_status: str
    form_version_id: UUID | None
    total_amount: Decimal
    currency: str
    created_at: datetime
    primary_name: str | None = None
    package_name: str | None = None
    participants: list[dict] = []
    access_token: str | None = None
