import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDMixin


class LoginCode(UUIDMixin, CreatedAtMixin, Base):
    """The 6-digit code for one sign-in. Only a keyed hash of the code is stored."""

    __tablename__ = "login_codes"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    sent_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resend_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    used_at: Mapped[datetime | None]
