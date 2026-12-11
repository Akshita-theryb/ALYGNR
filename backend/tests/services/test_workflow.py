import asyncio
import os
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import (
    Foundation,
    FoundationSection,
    GuidedQuestion,
    QuestionRound,
    Role,
    User,
    UserWorkspaceRole,
    Workspace,
)
from app.models.enums import BuildStep, FoundationStatus, SectionKey, UserRole
from app.services.exceptions import NotAllowedError, WorkflowError
from app.services.invitations import ensure_can_invite
from app.services.workflow import get_foundation_progress, move_to_step, start_or_resume_build

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="Set TEST_DATABASE_URL to a migrated test database"
)


def run_in_rollback(scenario):
    async def runner():
        engine = create_async_engine(TEST_DATABASE_URL)
        async with AsyncSession(engine, expire_on_commit=False) as session:
            try:
                await scenario(session)
            finally:
                await session.rollback()
        await engine.dispose()

    asyncio.run(runner())


async def add_user(session, workspace, role_name):
    user = User(
        full_name="Test", email_id=f"{uuid.uuid4()}@example.com", password_hash="not-a-real-hash"
    )
    session.add(user)
    await session.flush()
    role_id = await session.scalar(select(Role.id).where(Role.name == role_name))
    session.add(UserWorkspaceRole(user_id=user.id, workspace_id=workspace.id, role_id=role_id))
    await session.flush()
    return user


async def add_workspace(session):
    workspace = Workspace(name="Test")
    session.add(workspace)
    await session.flush()
    return workspace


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


def test_only_company_admin_invites_and_only_after_approval():
    async def scenario(session):
        workspace = await add_workspace(session)
        other_workspace = await add_workspace(session)
        admin = await add_user(session, workspace, UserRole.COMPANY_ADMIN)
        member = await add_user(session, workspace, UserRole.MEMBER)
        await start_or_resume_build(session, workspace.id, admin.id)

        with pytest.raises(WorkflowError):
            await ensure_can_invite(session, admin.id, workspace.id)

        foundation = await session.scalar(
            select(Foundation).where(Foundation.workspace_id == workspace.id)
        )
        foundation.status = FoundationStatus.APPROVED
        await session.flush()

        await ensure_can_invite(session, admin.id, workspace.id)
        assert (await get_foundation_progress(session, workspace.id)).can_invite
        with pytest.raises(NotAllowedError):
            await ensure_can_invite(session, member.id, workspace.id)
        with pytest.raises(NotAllowedError):
            await ensure_can_invite(session, admin.id, other_workspace.id)
        with pytest.raises(WorkflowError):
            await start_or_resume_build(session, workspace.id, admin.id)

    run_in_rollback(scenario)
