import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDMixin, pg_enum
from app.models.enums import BuildStatus, BuildStep, JobStatus, QuestionStatus, StopReason


class FoundationBuild(UUIDMixin, Base):
    __tablename__ = "foundation_builds"
    __table_args__ = (
        Index(
            "uq_foundation_builds_one_in_progress",
            "foundation_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        CheckConstraint("score_start BETWEEN 0 AND 100", name="score_start_range"),
        CheckConstraint("score_end BETWEEN 0 AND 100", name="score_end_range"),
    )

    foundation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundations.id"), index=True)
    chat_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_sessions.id"), unique=True
    )
    status: Mapped[BuildStatus] = mapped_column(
        pg_enum(BuildStatus, "build_status"), server_default=BuildStatus.IN_PROGRESS.value
    )
    current_step: Mapped[BuildStep] = mapped_column(
        pg_enum(BuildStep, "build_step"), server_default=BuildStep.SOURCES.value
    )
    stop_reason: Mapped[StopReason | None] = mapped_column(pg_enum(StopReason, "stop_reason"))
    job_status: Mapped[JobStatus | None] = mapped_column(pg_enum(JobStatus, "job_status"))
    job_error: Mapped[str | None] = mapped_column(Text)
    score_start: Mapped[int | None] = mapped_column(SmallInteger)
    score_end: Mapped[int | None] = mapped_column(SmallInteger)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]


class QuestionRound(UUIDMixin, CreatedAtMixin, Base):
    __tablename__ = "question_rounds"
    __table_args__ = (
        UniqueConstraint("build_id", "round_no"),
        CheckConstraint("round_no BETWEEN 1 AND 3", name="round_no_range"),
        CheckConstraint("score_before BETWEEN 0 AND 100", name="score_before_range"),
        CheckConstraint("score_after BETWEEN 0 AND 100", name="score_after_range"),
    )

    build_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundation_builds.id"))
    round_no: Mapped[int] = mapped_column(SmallInteger)
    score_before: Mapped[int] = mapped_column(SmallInteger)
    score_after: Mapped[int | None] = mapped_column(SmallInteger)
    submitted_at: Mapped[datetime | None]


class GuidedQuestion(UUIDMixin, Base):
    __tablename__ = "guided_questions"

    round_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("question_rounds.id"), index=True)
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foundation_sections.id"), index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    question: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    multi_select: Mapped[bool] = mapped_column(server_default=false())
    is_permission: Mapped[bool] = mapped_column(server_default=false())
    status: Mapped[QuestionStatus] = mapped_column(
        pg_enum(QuestionStatus, "question_status"), server_default=QuestionStatus.OPEN.value
    )
    selected_options: Mapped[list[str] | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]
