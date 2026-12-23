from typing import Literal

from pydantic import BaseModel, Field

Color = r"^#[0-9a-fA-F]{6}$"


class LayoutElement(BaseModel):
    type: Literal["text", "qr", "image", "shape", "photo"]
    x: int = Field(ge=0, le=2000)
    y: int = Field(ge=0, le=2000)
    w: int = Field(ge=1, le=2000)
    h: int = Field(ge=1, le=2000)
    content: str = Field(default="", max_length=500)
    font_size: int = Field(default=24, ge=8, le=120)
    color: str = Field(default="#111827", pattern=Color)
    align: Literal["left", "center", "right"] = "left"
    radius: int = Field(default=0, ge=0, le=200)
    src: str | None = Field(default=None, max_length=700_000)


class TicketLayout(BaseModel):
    width: int = Field(ge=400, le=2000)
    height: int = Field(ge=300, le=2000)
    background: str = Field(default="#ffffff", pattern=Color)
    elements: list[LayoutElement] = Field(max_length=40)


class TicketTemplateWrite(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(default="general", max_length=80)
    layout: TicketLayout
    is_default: bool = False


class ConfirmationTemplateWrite(BaseModel):
    subject: str = Field(min_length=2, max_length=240)
    heading: str = Field(min_length=2, max_length=240)
    body: str = Field(min_length=2, max_length=2000)
    include_qr: bool = True
