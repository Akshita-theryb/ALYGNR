import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Foundation
from app.models.enums import FoundationStatus
from app.services.exceptions import NotAllowedError, WorkflowError
from app.services.permissions import is_company_admin


async def ensure_can_invite(
    session: AsyncSession, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> None:
    """Only a Company Admin can invite, and only once the Foundation is approved."""
    if not await is_company_admin(session, user_id, workspace_id):
        raise NotAllowedError("Only a Company Admin can invite people.")

    status = await session.scalar(
        select(Foundation.status).where(Foundation.workspace_id == workspace_id)
    )
    if status != FoundationStatus.APPROVED:
        raise WorkflowError("Finish and approve your Foundation before inviting people.")
