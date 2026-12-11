from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import User
from app.services.auth_sessions import get_user_from_access_token
from app.services.exceptions import InvalidCredentialsError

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
