import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import URL_MAX_LENGTH
from app.models.enums import SourceKind, SourceStatus


class AddLinkRequest(BaseModel):
    url: str = Field(min_length=1, max_length=URL_MAX_LENGTH)


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: SourceKind
    type: str
    name: str
    url: str | None
    mime_type: str | None
    size_bytes: int | None
    status: SourceStatus
    read_summary: str | None
    error_message: str | None
    last_read_at: datetime | None
    added_at: datetime
