import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SourceKind, SourceStatus


class AddLinkRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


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
    added_at: datetime
