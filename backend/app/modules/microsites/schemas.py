from uuid import UUID

from pydantic import BaseModel, Field


class ThemePublic(BaseModel):
    id: UUID
    code: str
    name: str
    description: str | None
    layout: dict
    scope: str

    model_config = {"from_attributes": True}


class SectionPublic(BaseModel):
    id: UUID
    section_type: str
    sort_order: int
    content: dict
    is_visible: bool

    model_config = {"from_attributes": True}


class PagePublic(BaseModel):
    id: UUID
    slug: str
    title: str
    status: str
    sort_order: int
    seo_title: str | None
    seo_description: str | None
    seo_image_url: str | None
    canonical_url: str | None
    robots_index: bool
    sections: list[SectionPublic] = []

    model_config = {"from_attributes": True}


class PageUpdate(BaseModel):
    title: str | None = None
    slug: str | None = None
    status: str | None = None
    seo_title: str | None = None
    seo_description: str | None = None
    seo_image_url: str | None = None
    canonical_url: str | None = None
    robots_index: bool | None = None


class PageCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    slug: str | None = None


class SectionWrite(BaseModel):
    id: UUID | None = None
    section_type: str
    sort_order: int
    content: dict = {}
    is_visible: bool = True


class SectionsReplace(BaseModel):
    sections: list[SectionWrite]
