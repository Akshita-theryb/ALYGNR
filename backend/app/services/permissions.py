import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role, UserWorkspaceRole, Workspace
from app.models.enums import UserRole


async def is_company_admin(
    session: AsyncSession, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(UserWorkspaceRole.id)
        .join(Role, Role.id == UserWorkspaceRole.role_id)
        .join(Workspace, Workspace.id == UserWorkspaceRole.workspace_id)
        .where(
            UserWorkspaceRole.user_id == user_id,
            UserWorkspaceRole.workspace_id == workspace_id,
            Role.name == UserRole.COMPANY_ADMIN,
            Role.is_usable,
            Workspace.is_usable,
        )
    )
    return found is not None
