import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.deps import CompanyAdminDep, SessionDep
from app.core.constants import UPLOAD_NAME_MAX_LENGTH
from app.schemas.source import AddLinkRequest, SourceResponse
from app.services import sources, storage

router = APIRouter()

FILE_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
        },
    }
}


@router.get("", response_model=list[SourceResponse])
async def list_sources(workspace_id: uuid.UUID, user: CompanyAdminDep, session: SessionDep):
    return await sources.list_sources(session, workspace_id)


@router.post("/links", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def add_link(
    workspace_id: uuid.UUID, body: AddLinkRequest, user: CompanyAdminDep, session: SessionDep
):
    return await sources.add_link(session, workspace_id, user.id, body.url)


@router.post(
    "/files",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=FILE_BODY,
)
async def upload_file(
    workspace_id: uuid.UUID,
    file_name: Annotated[str, Query(min_length=1, max_length=UPLOAD_NAME_MAX_LENGTH)],
    request: Request,
    user: CompanyAdminDep,
    session: SessionDep,
):
    """Send the file itself as the request body, not as a form."""
    content_length = request.headers.get("content-length", "")
    if content_length.isdecimal() and int(content_length) > storage.max_upload_bytes():
        raise storage.file_too_large()
    return await sources.add_file(session, workspace_id, user.id, file_name, request.stream())


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_source(
    workspace_id: uuid.UUID, source_id: uuid.UUID, user: CompanyAdminDep, session: SessionDep
) -> None:
    await sources.remove_source(session, workspace_id, source_id)
