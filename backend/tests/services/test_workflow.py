import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    Foundation,
    FoundationSection,
    FoundationVersion,
    GuidedQuestion,
    QuestionRound,
)
from app.models.enums import BuildStep, FoundationStatus, SectionKey, UserRole
from app.services.exceptions import WorkflowError
from app.services.workflow import get_foundation_progress, move_to_step, start_or_resume_build
from tests.db import add_user, add_workspace, needs_database, run_in_rollback

pytestmark = needs_database


def test_user_returns_to_the_question_round_they_left():
    async def scenario(session):
        workspace = await add_workspace(session)
        admin = await add_user(session, workspace, UserRole.COMPANY_ADMIN)
        assert (await get_foundation_progress(session, workspace.id)).status == "not_started"

        build = await start_or_resume_build(session, workspace.id, admin.id)
        progress = await get_foundation_progress(session, workspace.id)
        assert progress.current_step == BuildStep.SOURCES

        for step in (BuildStep.ANALYSIS, BuildStep.LINES, BuildStep.QUESTIONS):
            move_to_step(build, step)
        section = FoundationSection(
            foundation_id=build.foundation_id, section_key=SectionKey.VOICE
        )
        question_round = QuestionRound(build_id=build.id, round_no=1, score_before=50)
        session.add_all([section, question_round])
        await session.flush()
        for position, chosen in enumerate([["A"], None, None], start=1):
            session.add(
                GuidedQuestion(
                    round_id=question_round.id,
                    section_id=section.id,
                    position=position,
                    question="Which one?",
                    options=[{"label": "A", "source_id": None, "is_guess": True}],
                    selected_options=chosen,
                )
            )
        await session.flush()

        resumed = await start_or_resume_build(session, workspace.id, admin.id)
        assert resumed.id == build.id
        progress = await get_foundation_progress(session, workspace.id)
        assert progress.message == "You were on question round 1: 1 of 3 answered."
        assert not progress.can_invite

    run_in_rollback(scenario)


def test_steps_cannot_be_skipped():
    async def scenario(session):
        workspace = await add_workspace(session)
        admin = await add_user(session, workspace, UserRole.COMPANY_ADMIN)
        build = await start_or_resume_build(session, workspace.id, admin.id)
        with pytest.raises(WorkflowError):
            move_to_step(build, BuildStep.CONFIRM)

    run_in_rollback(scenario)


def test_an_approved_foundation_allows_invites_and_cannot_be_built_again():
    async def scenario(session):
        workspace = await add_workspace(session)
        admin = await add_user(session, workspace, UserRole.COMPANY_ADMIN)
        await start_or_resume_build(session, workspace.id, admin.id)
        assert not (await get_foundation_progress(session, workspace.id)).can_invite

        foundation = await session.scalar(
            select(Foundation).where(Foundation.workspace_id == workspace.id)
        )
        foundation.status = FoundationStatus.APPROVED
        await session.flush()

        assert (await get_foundation_progress(session, workspace.id)).can_invite
        with pytest.raises(WorkflowError):
            await start_or_resume_build(session, workspace.id, admin.id)

    run_in_rollback(scenario)


def test_a_foundation_cannot_have_two_versions_with_the_same_number():
    async def scenario(session):
        workspace = await add_workspace(session)
        admin = await add_user(session, workspace, UserRole.COMPANY_ADMIN)
        build = await start_or_resume_build(session, workspace.id, admin.id)
        foundation = await session.get(Foundation, build.foundation_id)
        assert foundation.version_no == 0

        def version():
            return FoundationVersion(
                foundation_id=foundation.id, version_no=1, content={}, approved_by=admin.id
            )

        session.add(version())
        await session.flush()
        session.add(version())
        with pytest.raises(IntegrityError):
            await session.flush()

    run_in_rollback(scenario)
