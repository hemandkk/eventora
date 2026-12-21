from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ImportMappingUpdate(BaseModel):
    column_mapping: dict[str, str]
    package_id: UUID | None = None


class ImportJobPublic(BaseModel):
    id: UUID
    event_id: UUID
    file_name: str
    status: str
    package_id: UUID | None
    column_mapping: dict
    headers: list
    total_rows: int
    success_count: int
    failure_count: int
    skip_count: int
    duplicate_count: int
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}
