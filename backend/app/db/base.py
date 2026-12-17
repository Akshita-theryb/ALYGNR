import uuid
from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import ColumnElement, DateTime, MetaData, and_, func, true
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}


class UUIDMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class UpdatedAtMixin:
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=lambda: datetime.now(UTC)
    )


class SoftDeleteMixin:
    """`is_usable` is false once the row is switched off or deleted."""

    is_active: Mapped[bool] = mapped_column(server_default=true())
    deleted_at: Mapped[datetime | None]

    @hybrid_property
    def is_usable(self) -> bool:
        return self.is_active and self.deleted_at is None

    @is_usable.inplace.expression
    @classmethod
    def _is_usable_expression(cls) -> ColumnElement[bool]:
        return and_(cls.is_active, cls.deleted_at.is_(None))


def pg_enum(enum_cls: type[Enum], name: str) -> SAEnum:
    """Native PostgreSQL enum that stores the member values, not their names."""
    return SAEnum(enum_cls, name=name, values_callable=lambda cls: [m.value for m in cls])
