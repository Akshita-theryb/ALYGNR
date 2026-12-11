import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatSession, Foundation, FoundationBuild, GuidedQuestion, QuestionRound
from app.models.enums import BuildStatus, BuildStep, ChatModule, FoundationStatus, QuestionStatus
from app.schemas.workflow import FoundationProgress
from app.services.exceptions import WorkflowError

NEXT_STEPS = {
    BuildStep.SOURCES: {BuildStep.ANALYSIS},
    BuildStep.ANALYSIS: {BuildStep.LINES, BuildStep.SOURCES},
    BuildStep.LINES: {BuildStep.QUESTIONS, BuildStep.CONFIRM},
    BuildStep.QUESTIONS: {BuildStep.CONFIRM},
}

STEP_MESSAGES = {
    BuildStep.SOURCES: "You were adding your links and files.",
    BuildStep.ANALYSIS: "Your sources were being analysed.",
    BuildStep.LINES: "You were confirming your lines of business.",
    BuildStep.QUESTIONS: "You were about to answer a few questions.",
    BuildStep.CONFIRM: "Your Foundation is ready. Review it and approve.",
    BuildStep.DONE: "Your Foundation is approved.",
}


async def _in_progress_build(
    session: AsyncSession, foundation_id: uuid.UUID
) -> FoundationBuild | None:
    return await session.scalar(
        select(FoundationBuild).where(
            FoundationBuild.foundation_id == foundation_id,
            FoundationBuild.status == BuildStatus.IN_PROGRESS,
        )
    )


async def start_or_resume_build(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> FoundationBuild:
    """Return the unfinished build, or start one. The caller commits."""
    await session.execute(
        insert(Foundation)
        .values(workspace_id=workspace_id)
        .on_conflict_do_nothing(index_elements=[Foundation.workspace_id])
    )
    foundation = (
        await session.scalars(
            select(Foundation).where(Foundation.workspace_id == workspace_id).with_for_update()
        )
    ).one()
    if foundation.status == FoundationStatus.APPROVED:
        raise WorkflowError("The Foundation is already approved.")

    build = await _in_progress_build(session, foundation.id)
    if build:
        return build

    chat = ChatSession(
        workspace_id=workspace_id, module=ChatModule.FOUNDATION_BUILDER, started_by=user_id
    )
    session.add(chat)
    await session.flush()
    build = FoundationBuild(foundation_id=foundation.id, chat_session_id=chat.id)
    session.add(build)
    await session.flush()
    return build


async def lock_build_for_sources(
    session: AsyncSession, workspace_id: uuid.UUID
) -> FoundationBuild:
    """Return the build, locked, if its links and files can still be changed."""
    build = await session.scalar(
        select(FoundationBuild)
        .join(Foundation, Foundation.id == FoundationBuild.foundation_id)
        .where(
            Foundation.workspace_id == workspace_id,
            FoundationBuild.status == BuildStatus.IN_PROGRESS,
        )
        .with_for_update(of=FoundationBuild)
    )
    if build is None:
        raise WorkflowError("Start building the Foundation first.")
    if build.current_step != BuildStep.SOURCES:
        raise WorkflowError("Links and files can only be changed before the analysis.")
    return build


def record_activity(build: FoundationBuild) -> None:
    build.last_activity_at = datetime.now(UTC)


def move_to_step(build: FoundationBuild, step: BuildStep) -> None:
    if step not in NEXT_STEPS.get(build.current_step, set()):
        raise WorkflowError(f"Cannot go from {build.current_step} to {step}.")
    build.current_step = step
    record_activity(build)


async def get_foundation_progress(
    session: AsyncSession, workspace_id: uuid.UUID
) -> FoundationProgress:
    """Tell a returning user where the company left off."""
    foundation = await session.scalar(
        select(Foundation).where(Foundation.workspace_id == workspace_id)
    )
    if foundation and foundation.status == FoundationStatus.APPROVED:
        return FoundationProgress(
            status="approved", message=STEP_MESSAGES[BuildStep.DONE], can_invite=True
        )

    build = await _in_progress_build(session, foundation.id) if foundation else None
    if build is None:
        return FoundationProgress(status="not_started", message="Let's build your Foundation.")

    progress = FoundationProgress(
        status="in_progress",
        message=STEP_MESSAGES[build.current_step],
        build_id=build.id,
        chat_session_id=build.chat_session_id,
        current_step=build.current_step,
        last_activity_at=build.last_activity_at,
    )
    if build.current_step == BuildStep.QUESTIONS:
        await _add_question_progress(session, build.id, progress)
    return progress


async def _add_question_progress(
    session: AsyncSession, build_id: uuid.UUID, progress: FoundationProgress
) -> None:
    current_round = await session.scalar(
        select(QuestionRound)
        .where(QuestionRound.build_id == build_id)
        .order_by(QuestionRound.round_no.desc())
        .limit(1)
    )
    if current_round is None:
        return

    questions = (
        await session.scalars(
            select(GuidedQuestion).where(GuidedQuestion.round_id == current_round.id)
        )
    ).all()
    filled = sum(
        bool(q.selected_options or q.note) or q.status == QuestionStatus.NOT_SURE
        for q in questions
    )
    progress.round_no = current_round.round_no
    progress.questions_filled = filled
    progress.questions_total = len(questions)
    if current_round.submitted_at:
        progress.message = f"Your round {current_round.round_no} answers were being checked."
    else:
        progress.message = (
            f"You were on question round {current_round.round_no}: "
            f"{filled} of {len(questions)} answered."
        )
