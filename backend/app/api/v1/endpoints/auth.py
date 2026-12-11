from typing import Annotated

from fastapi import APIRouter, Cookie, Response, status

from app.api.deps import CurrentUserDep, SessionDep
from app.core.config import settings
from app.schemas.auth import (
    AccessToken,
    CurrentUser,
    LoginRequest,
    MfaRequired,
    VerifyCodeRequest,
)
from app.services import auth, auth_sessions
from app.services.auth_sessions import SessionTokens
from app.services.exceptions import InvalidCredentialsError

router = APIRouter()

REFRESH_COOKIE = "refresh_token"
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE, include_in_schema=False)]

# JavaScript cannot read this cookie, and browsers send it only to the auth endpoints.
COOKIE_OPTIONS = {
    "path": f"{settings.API_V1_PREFIX}/auth",
    "httponly": True,
    "secure": settings.COOKIE_SECURE,
    "samesite": "strict",
}


def _send_tokens(response: Response, tokens: SessionTokens) -> AccessToken:
    response.set_cookie(
        REFRESH_COOKIE, tokens.refresh_token, expires=tokens.refresh_expires_at, **COOKIE_OPTIONS
    )
    response.headers["Cache-Control"] = "no-store"
    return AccessToken(
        access_token=tokens.access_token, expires_in=settings.ACCESS_TOKEN_MINUTES * 60
    )


@router.post("/login")
async def login(body: LoginRequest, session: SessionDep) -> MfaRequired:
    token = await auth.check_password(session, body.email, body.password)
    return MfaRequired(mfa_token=token, expires_in=settings.MFA_TOKEN_MINUTES * 60)


@router.post("/verify-code")
async def verify_code(
    body: VerifyCodeRequest, response: Response, session: SessionDep
) -> AccessToken:
    return _send_tokens(response, await auth.check_code(session, body.mfa_token, body.code))


@router.post("/refresh")
async def refresh(
    response: Response, session: SessionDep, refresh_token: RefreshCookie = None
) -> AccessToken:
    if refresh_token is None:
        raise InvalidCredentialsError("Please sign in.")
    return _send_tokens(response, await auth_sessions.refresh_session(session, refresh_token))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, session: SessionDep, refresh_token: RefreshCookie = None
) -> None:
    if refresh_token:
        await auth_sessions.end_session(session, refresh_token)
    response.delete_cookie(REFRESH_COOKIE, **COOKIE_OPTIONS)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(response: Response, user: CurrentUserDep, session: SessionDep) -> None:
    await auth_sessions.end_all_sessions(session, user.id)
    response.delete_cookie(REFRESH_COOKIE, **COOKIE_OPTIONS)


@router.get("/me")
async def me(user: CurrentUserDep, session: SessionDep) -> CurrentUser:
    return await auth.describe_user(session, user)
