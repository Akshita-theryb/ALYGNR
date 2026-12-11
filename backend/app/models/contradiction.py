import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDMixin, pg_enum
from app.models.enums import ContradictionResolution, ContradictionStatus, ContradictionType


class Contradiction(UUIDMixin, CreatedAtMixin, Base):
    __tablename__ = "contradictions"

    foundation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundations.id"), index=True)
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foundation_sections.id"), index=True
    )
    type: Mapped[ContradictionType] = mapped_column(
        pg_enum(ContradictionType, "contradiction_type")
    )
    topic: Mapped[str] = mapped_column(Text)
    matters: Mapped[bool] = mapped_column(server_default=true())
    picked_value: Mapped[str] = mapped_column(Text)
    picked_source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sources.id"))
    picked_location: Mapped[str | None] = mapped_column(Text)
    picked_date: Mapped[date | None]
    picked_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("foundation_items.id", ondelete="SET NULL")
    )
    other_value: Mapped[str] = mapped_column(Text)
    other_source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sources.id"))
    other_location: Mapped[str | None] = mapped_column(Text)
    other_date: Mapped[date | None]
    other_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("foundation_items.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[ContradictionStatus] = mapped_column(
        pg_enum(ContradictionStatus, "contradiction_status"),
        server_default=ContradictionStatus.OPEN.value,
    )
    resolution: Mapped[ContradictionResolution | None] = mapped_column(
        pg_enum(ContradictionResolution, "contradiction_resolution")
    )
    context: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
