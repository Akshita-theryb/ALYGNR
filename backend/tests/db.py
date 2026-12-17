import asyncio
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import Role, User, UserWorkspaceRole, Workspace
from tests.constants import EMAIL_DOMAIN, TEST_DATABASE_URL

needs_database = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="Set TEST_DATABASE_URL to a migrated test database"
)


def run_in_rollback(scenario):
    """Run the scenario and undo everything, even what the code under test commits."""

    async def runner():
        engine = create_async_engine(TEST_DATABASE_URL)
        async with engine.connect() as connection:
            transaction = await connection.begin()
            async with AsyncSession(
                connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
            ) as session:
                await scenario(session)
            await transaction.rollback()
        await engine.dispose()

    asyncio.run(runner())


async def add_user(session, workspace, role_name, password_hash="not-a-real-hash"):
    user = User(
        full_name="Test", email_id=f"{uuid.uuid4()}@{EMAIL_DOMAIN}", password_hash=password_hash
    )
    session.add(user)
    await session.flush()
    role_id = await session.scalar(select(Role.id).where(Role.name == role_name))
    session.add(
        UserWorkspaceRole(
            user_id=user.id, workspace_id=workspace.id if workspace else None, role_id=role_id
        )
    )
    await session.flush()
    return user


async def add_workspace(session):
    workspace = Workspace(name="Test")
    session.add(workspace)
    await session.flush()
    return workspace
