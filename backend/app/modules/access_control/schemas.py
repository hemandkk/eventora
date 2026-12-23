from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, model_validator

Kind = Literal["entrance", "meal", "vip", "workshop", "exhibition", "restricted", "session"]
Status = Literal["active", "inactive"]


class RuleInput(BaseModel):
    package_id: UUID
    uses: int = Field(default=1, ge=1, le=100)


class PointWrite(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Kind
    location: str | None = Field(default=None, max_length=160)
    opens_at: AwareDatetime | None = None
    closes_at: AwareDatetime | None = None
    capacity: int | None = Field(default=None, ge=1)
    status: Status = "active"
    rules: list[RuleInput] = Field(default=[], max_length=100)

    @model_validator(mode="after")
    def _window(self):
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValueError("Closing time must be after opening time")
        return self


class CounterWrite(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    status: Status = "active"


class OverrideWrite(BaseModel):
    ticket_code: str = Field(min_length=1, max_length=40)
    # None removes the override, 0 blocks the person.
    uses: int | None = Field(default=None, ge=0, le=100)
    reason: str = Field(min_length=3, max_length=500)


class AccessScanRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=120)
    counter_id: UUID | None = None


class UnverifiedScan(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=120)
    captured_at: AwareDatetime


class UnverifiedBatch(BaseModel):
    items: list[UnverifiedScan] = Field(min_length=1, max_length=200)


class StaffUnverifiedBatch(UnverifiedBatch):
    access_point_id: UUID | None = None
    counter_id: UUID | None = None
    station: str = Field(default="Main entrance", min_length=1, max_length=80)


class Reverse(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    access_point_id: UUID | None = None
    counter_id: UUID | None = None


class PairRequest(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class CardAssign(BaseModel):
    uid: str = Field(min_length=4, max_length=64, pattern=r"^[0-9A-Za-z:\- ]+$")
