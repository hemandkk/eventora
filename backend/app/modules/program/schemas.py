from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Link(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    url: HttpUrl


class SpeakerWrite(BaseModel):
    name: Name
    designation: str | None = Field(default=None, max_length=120)
    organization: str | None = Field(default=None, max_length=120)
    bio: str | None = Field(default=None, max_length=4000)
    links: list[Link] = Field(default_factory=list, max_length=6)
    published: bool = False
    sort_order: int = 0


class SessionWrite(BaseModel):
    title: Title
    description: str | None = Field(default=None, max_length=4000)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    hall: str | None = Field(default=None, max_length=120)
    capacity: int | None = Field(default=None, ge=1)
    published: bool = False
    speaker_ids: list[UUID] = Field(default_factory=list, max_length=20)
    track_attendance: bool = False

    @model_validator(mode="after")
    def ordered(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("A session must end after it starts")
        return self


class SponsorWrite(BaseModel):
    kind: Literal["sponsor", "partner"] = "sponsor"
    name: Name
    category: str | None = Field(default=None, max_length=60)
    website: HttpUrl | None = None
    published: bool = False
    sort_order: int = 0


class ExhibitorWrite(BaseModel):
    name: Name
    booth: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=4000)
    website: HttpUrl | None = None
    published: bool = False
    staff_limit: int = Field(default=5, ge=0, le=100)


class PassWrite(BaseModel):
    ticket_code: str = Field(min_length=3, max_length=40)


class Video(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    url: HttpUrl


class AlbumWrite(BaseModel):
    name: Name
    description: str | None = Field(default=None, max_length=2000)
    visibility: Literal["draft", "attendees", "public"] = "draft"
    allow_download: bool = False
    videos: list[Video] = Field(default_factory=list, max_length=20)


class FaceSettings(BaseModel):
    enabled: bool
    retention_days: int = Field(default=30, ge=1, le=365)


class FaceConsent(BaseModel):
    participant_id: UUID
    # The registrant confirms they are this person, or their parent or guardian.
    confirmed: Literal[True]


class CertificateWrite(BaseModel):
    title: Title
    body: str = Field(min_length=1, max_length=1000)
    signatory: str | None = Field(default=None, max_length=120)
    requirement: Literal["checked_in", "registered"] = "checked_in"
    released: bool = False


class Question(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{1,30}$")
    label: str = Field(min_length=1, max_length=300)
    type: Literal["rating", "text", "choice"]
    required: bool = False
    options: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def choices(self):
        if self.type == "choice" and len(self.options) < 2:
            raise ValueError("A choice question needs at least two options")
        return self


class FeedbackWrite(BaseModel):
    title: Title
    session_id: UUID | None = None
    questions: list[Question] = Field(min_length=1, max_length=30)
    status: Literal["open", "closed"] = "closed"

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.id for item in self.questions}) != len(self.questions):
            raise ValueError("Question ids must be unique")
        return self


class FeedbackSubmit(BaseModel):
    participant_id: UUID
    answers: dict[str, int | str]


class Published(BaseModel):
    at: datetime
