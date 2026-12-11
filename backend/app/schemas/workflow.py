import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.enums import BuildStep


class FoundationProgress(BaseModel):
    status: Literal["not_started", "in_progress", "approved"]
    message: str
    can_invite: bool = False
    build_id: uuid.UUID | None = None
    chat_session_id: uuid.UUID | None = None
    current_step: BuildStep | None = None
    round_no: int | None = None
    questions_filled: int | None = None
    questions_total: int | None = None
    last_activity_at: datetime | None = None
