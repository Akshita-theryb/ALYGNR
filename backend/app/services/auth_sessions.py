import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import REFRESH_REUSE_GRACE
from app.core.security import (
    create_access_token,
    create_refresh_secret,
    hash_refresh_secret,
    read_access_token,
)
from app.models import AuthSession, User
from app.services.exceptions import InvalidCredentialsError


@dataclass
class SessionTokens:
    access_token: str
    refresh_token: str
    refresh_expires_at: datetime
    remember_me: bool


def _issue_tokens(auth_session: AuthSession, secret: str) -> SessionTokens:
    return SessionTokens(
        access_token=create_access_token(auth_session.user_id, auth_session.id),
        refresh_token=f"{auth_session.id}.{secret}",
        refresh_expires_at=auth_session.expires_at,
        remember_me=auth_session.remember_me,
    )


def _expires_at(now: datetime, started_at: datetime, remember_me: bool) -> datetime:
    """Unused sessions end after the idle limit, and every session ends at the maximum."""
    if remember_me:
        idle_limit = timedelta(days=settings.REFRESH_TOKEN_DAYS)
    else:
        idle_limit = timedelta(hours=settings.SHORT_SESSION_HOURS)
    return min(now + idle_limit, started_at + timedelta(days=settings.SESSION_MAX_DAYS))


def _split_refresh_token(token: str) -> tuple[uuid.UUID, str] | None:
    session_id, _, secret = token.partition(".")
    try:
        return uuid.UUID(session_id), hash_refresh_secret(secret)
    except ValueError:
        return None


async def start_session(
    session: AsyncSession, user_id: uuid.UUID, remember_me: bool = False
) -> SessionTokens:
    """Create the session for a completed sign-in. The caller commits."""
    now = datetime.now(UTC)
    await session.execute(
        delete(AuthSession).where(AuthSession.user_id == user_id, AuthSession.expires_at < now)
    )
    secret = create_refresh_secret()
    auth_session = AuthSession(
        user_id=user_id,
        token_hash=hash_refresh_secret(secret),
        remember_me=remember_me,
        expires_at=_expires_at(now, now, remember_me),
    )
    session.add(auth_session)
    await session.flush()
    return _issue_tokens(auth_session, secret)


async def refresh_session(session: AsyncSession, refresh_token: str) -> SessionTokens:
    """Swap a refresh token for new tokens. Each refresh token works once."""
    error = InvalidCredentialsError("Your session has ended. Please sign in again.")
    parts = _split_refresh_token(refresh_token)
    if parts is None:
        raise error
    session_id, token_hash = parts

    now = datetime.now(UTC)
    auth_session = await session.scalar(
        select(AuthSession)
        .join(User, User.id == AuthSession.user_id)
        .where(
            AuthSession.id == session_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            User.is_usable,
        )
        .with_for_update(of=AuthSession)
    )
    if auth_session is None:
        raise error

    if not hmac.compare_digest(token_hash, auth_session.token_hash):
        just_replaced = (
            token_hash == auth_session.previous_token_hash
            and now - auth_session.refreshed_at < REFRESH_REUSE_GRACE
        )
        if just_replaced:
            raise InvalidCredentialsError("This session was just refreshed. Please try again.")
        auth_session.revoked_at = now
        await session.commit()
        raise error

    secret = create_refresh_secret()
    auth_session.previous_token_hash = auth_session.token_hash
    auth_session.token_hash = hash_refresh_secret(secret)
    auth_session.refreshed_at = now
    auth_session.expires_at = _expires_at(now, auth_session.created_at, auth_session.remember_me)
    await session.commit()
    return _issue_tokens(auth_session, secret)


async def end_session(session: AsyncSession, refresh_token: str) -> None:
    parts = _split_refresh_token(refresh_token)
    if parts is None:
        return
    session_id, token_hash = parts
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.id == session_id,
            AuthSession.token_hash == token_hash,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def end_all_sessions(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def get_user_from_access_token(session: AsyncSession, token: str) -> User:
    """Check the session too, so signing out works before the token expires."""
    ids = read_access_token(token)
    user = None
    if ids:
        user_id, session_id = ids
        user = await session.scalar(
            select(User)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(
                User.id == user_id,
                User.is_usable,
                AuthSession.id == session_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
        )
    if user is None:
        raise InvalidCredentialsError("Please sign in.")
    return user
