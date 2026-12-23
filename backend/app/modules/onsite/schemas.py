from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.modules.registrations.schemas import PersonInput
from app.modules.tickets.schemas import TicketLayout

Station = Field(default="Main entrance", min_length=1, max_length=80)
CounterMethod = Literal["cash", "upi", "bank_transfer", "manual"]


class ScanRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    station: str = Station
    idempotency_key: str = Field(min_length=8, max_length=120)


class UndoCheckIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class SpotRegistration(BaseModel):
    package_id: UUID
    primary: PersonInput
    companions: list[PersonInput] = Field(default=[], max_length=20)


class CounterPayment(BaseModel):
    method: CounterMethod
    reference: str | None = Field(default=None, max_length=160)


class SpotRequest(SpotRegistration):
    payment: CounterPayment | None = None

    @field_validator("primary")
    @classmethod
    def _named(cls, value: PersonInput) -> PersonInput:
        if not value.full_name.strip():
            raise ValueError("Name is required")
        return value


class BadgeWrite(BaseModel):
    layout: TicketLayout


class BadgePrint(BaseModel):
    ticket_ids: list[UUID] = Field(min_length=1, max_length=100)
