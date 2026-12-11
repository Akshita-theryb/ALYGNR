import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Foundation, Role, UserWorkspaceRole
from app.models.enums import FoundationStatus, UserRole
from app.services.exceptions import NotAllowedError, WorkflowError


async def ensure_can_invite(
    session: AsyncSession, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> None:
    """Only a Company Admin can invite, and only once the Foundation is approved."""
    is_admin = await session.scalar(
        select(UserWorkspaceRole.id)
        .join(Role, Role.id == UserWorkspaceRole.role_id)
        .where(
            UserWorkspaceRole.user_id == user_id,
            UserWorkspaceRole.workspace_id == workspace_id,
            Role.name == UserRole.COMPANY_ADMIN,
            Role.is_active,
        )
    )
    if not is_admin:
        raise NotAllowedError("Only a Company Admin can invite people.")

    status = await session.scalar(
        select(Foundation.status).where(Foundation.workspace_id == workspace_id)
    )
    if status != FoundationStatus.APPROVED:
        raise WorkflowError("Finish and approve your Foundation before inviting people.")
