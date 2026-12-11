import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, String, Text, UniqueConstraint, false, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin, pg_enum
from app.models.enums import ContentStatus, SourceKind, SourceStatus


class Source(UUIDMixin, Base):
    __tablename__ = "sources"

    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    kind: Mapped[SourceKind] = mapped_column(pg_enum(SourceKind, "source_kind"))
    type: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(Text)
    mime_type: Mapped[str | None] = mapped_column(String(255))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[SourceStatus] = mapped_column(
        pg_enum(SourceStatus, "source_status"), server_default=SourceStatus.PENDING.value
    )
    read_summary: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    is_company_terms: Mapped[bool] = mapped_column(server_default=false())
    is_active: Mapped[bool] = mapped_column(server_default=true())
    added_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_read_at: Mapped[datetime | None]


class SourceContent(UUIDMixin, Base):
    __tablename__ = "source_contents"
    __table_args__ = (UniqueConstraint("source_id", "position"),)

    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"))
    position: Mapped[int]
    location: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ContentStatus] = mapped_column(pg_enum(ContentStatus, "content_status"))
    skip_reason: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())
