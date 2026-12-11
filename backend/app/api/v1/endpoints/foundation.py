import uuid

from fastapi import APIRouter

from app.api.deps import CompanyAdminDep, SessionDep
from app.schemas.workflow import FoundationProgress
from app.services import workflow

router = APIRouter()


@router.post("/build")
async def start_or_resume_build(
    workspace_id: uuid.UUID, user: CompanyAdminDep, session: SessionDep
) -> FoundationProgress:
    await workflow.start_or_resume_build(session, workspace_id, user.id)
    await session.commit()
    return await workflow.get_foundation_progress(session, workspace_id)
