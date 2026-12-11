import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UpdatedAtMixin, UUIDMixin, pg_enum
from app.models.enums import (
    BusinessType,
    FixStatus,
    FoundationStatus,
    ItemBasis,
    SectionKey,
    Verdict,
)

business_type_enum = pg_enum(BusinessType, "business_type")


class Foundation(UUIDMixin, CreatedAtMixin, Base):
    __tablename__ = "foundations"
    __table_args__ = (CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), unique=True)
    status: Mapped[FoundationStatus] = mapped_column(
        pg_enum(FoundationStatus, "foundation_status"),
        server_default=FoundationStatus.DRAFT.value,
    )
    business_type: Mapped[BusinessType | None] = mapped_column(business_type_enum)
    business_type_reason: Mapped[str | None] = mapped_column(Text)
    score: Mapped[int | None] = mapped_column(SmallInteger)
    version_no: Mapped[int] = mapped_column(server_default="1")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None]


class BusinessLine(UUIDMixin, Base):
    __tablename__ = "business_lines"

    foundation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundations.id"), index=True)
    name: Mapped[str] = mapped_column(Text)
    business_type: Mapped[BusinessType] = mapped_column(business_type_enum)
    note: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(SmallInteger)


class FoundationSection(UUIDMixin, UpdatedAtMixin, Base):
    __tablename__ = "foundation_sections"
    __table_args__ = (
        UniqueConstraint(
            "foundation_id",
            "business_line_id",
            "section_key",
            name="uq_foundation_sections_level_section",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "(section_key IN ('positioning', 'voice', 'rules')) = (business_line_id IS NULL)",
            name="section_matches_level",
        ),
    )

    foundation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundations.id"))
    business_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_lines.id"), index=True
    )
    section_key: Mapped[SectionKey] = mapped_column(pg_enum(SectionKey, "section_key"))
    verdict: Mapped[Verdict | None] = mapped_column(pg_enum(Verdict, "verdict"))
    fix_draft: Mapped[str | None] = mapped_column(Text)
    fix_changes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    fix_status: Mapped[FixStatus | None] = mapped_column(pg_enum(FixStatus, "fix_status"))


class FoundationItem(UUIDMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "foundation_items"

    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foundation_sections.id"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    basis: Mapped[ItemBasis] = mapped_column(pg_enum(ItemBasis, "item_basis"))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    position: Mapped[int] = mapped_column(SmallInteger)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class FoundationItemSource(Base):
    __tablename__ = "foundation_item_sources"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foundation_items.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id"), primary_key=True, index=True
    )


class FoundationItemLine(Base):
    __tablename__ = "foundation_item_lines"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foundation_items.id", ondelete="CASCADE"), primary_key=True
    )
    business_line_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("business_lines.id"), primary_key=True, index=True
    )
