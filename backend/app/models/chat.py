import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDMixin, pg_enum
from app.models.enums import ChatModule, MessageType, Sender


class ChatSession(UUIDMixin, Base):
    __tablename__ = "chat_sessions"

    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    module: Mapped[ChatModule] = mapped_column(pg_enum(ChatModule, "chat_module"))
    started_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]


class ChatMessage(UUIDMixin, CreatedAtMixin, Base):
    __tablename__ = "chat_history"
    __table_args__ = (UniqueConstraint("chat_session_id", "seq"),)

    chat_session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_sessions.id"))
    seq: Mapped[int]
    sender: Mapped[Sender] = mapped_column(pg_enum(Sender, "sender"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    message_type: Mapped[MessageType] = mapped_column(pg_enum(MessageType, "message_type"))
    content: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
