import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import User
from app.services.auth_sessions import get_user_from_access_token
from app.services.exceptions import InvalidCredentialsError, NotAllowedError
from app.services.permissions import is_company_admin

SessionDep = Annotated[AsyncSession, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise InvalidCredentialsError("Please sign in.")
    return await get_user_from_access_token(session, credentials.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_company_admin(
    workspace_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> User:
    if not await is_company_admin(session, user.id, workspace_id):
        raise NotAllowedError("Only a Company Admin can build the Foundation.")
    return user


CompanyAdminDep = Annotated[User, Depends(get_company_admin)]
