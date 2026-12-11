import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_mfa_token,
    hash_password,
    read_mfa_token,
    verify_mfa_code,
    verify_password,
)
from app.models import Role, User, UserWorkspaceRole, Workspace
from app.models.enums import UserRole
from app.schemas.auth import CurrentUser, Membership
from app.services.auth_sessions import SessionTokens, start_session
from app.services.exceptions import AccountLockedError, InvalidCredentialsError
from app.services.workflow import get_foundation_progress

# Checked when the email is unknown, so the reply takes as long as for a real user.
_UNKNOWN_USER_HASH = hash_password("unknown-user")


async def _get_user_for_update(
    session: AsyncSession, condition: ColumnElement[bool]
) -> User | None:
    # The row lock makes parallel guesses count one by one.
    return await session.scalar(select(User).where(condition, User.is_active).with_for_update())


def _locked_error() -> AccountLockedError:
    return AccountLockedError(
        f"Too many wrong attempts. Try again in {settings.LOGIN_LOCK_MINUTES} minutes."
    )


def _check_lock(user: User) -> None:
    if user.locked_until is None:
        return
    if user.locked_until > datetime.now(UTC):
        raise _locked_error()
    user.locked_until = None
    user.fail_count = 0


async def _record_failure(session: AsyncSession, user: User, message: str) -> None:
    """Count the wrong attempt, save it, and raise the error to show."""
    user.fail_count += 1
    locked = user.fail_count >= settings.MAX_LOGIN_FAILURES
    if locked:
        user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
    await session.commit()
    if locked:
        raise _locked_error()
    raise InvalidCredentialsError(message)


async def check_password(session: AsyncSession, email: str, password: str) -> str:
    """Step 1: check the password and return a short-lived token for the code step."""
    message = "The email or password is wrong."
    user = await _get_user_for_update(session, User.email_id == email)
    if user is None:
        await asyncio.to_thread(verify_password, password, _UNKNOWN_USER_HASH)
        raise InvalidCredentialsError(message)

    _check_lock(user)
    if not await asyncio.to_thread(verify_password, password, user.password_hash):
        await _record_failure(session, user, message)
    # Failures are cleared only after the code, or the code could be guessed forever.
    await session.commit()
    return create_mfa_token(user.id)


async def check_code(session: AsyncSession, mfa_token: str, code: str) -> SessionTokens:
    """Step 2: check the 6-digit code and sign the user in."""
    user_id = read_mfa_token(mfa_token)
    user = await _get_user_for_update(session, User.id == user_id) if user_id else None
    if user is None:
        raise InvalidCredentialsError("Your sign-in expired. Please sign in again.")

    _check_lock(user)
    if not verify_mfa_code(code):
        await _record_failure(session, user, "That code is not right.")
    user.fail_count = 0
    user.last_login_at = datetime.now(UTC)
    tokens = await start_session(session, user.id)
    await session.commit()
    return tokens


async def describe_user(session: AsyncSession, user: User) -> CurrentUser:
    rows = await session.execute(
        select(UserWorkspaceRole.workspace_id, Workspace.name, Role.name)
        .join(Role, Role.id == UserWorkspaceRole.role_id)
        .outerjoin(Workspace, Workspace.id == UserWorkspaceRole.workspace_id)
        .where(
            UserWorkspaceRole.user_id == user.id,
            Role.is_active,
            or_(UserWorkspaceRole.workspace_id.is_(None), Workspace.is_active),
        )
        .order_by(Workspace.name)
    )
    return CurrentUser(
        id=user.id,
        full_name=user.full_name,
        email=user.email_id,
        memberships=[
            await _describe_membership(session, workspace_id, workspace_name, role)
            for workspace_id, workspace_name, role in rows.all()
        ],
    )


async def _describe_membership(
    session: AsyncSession, workspace_id: uuid.UUID | None, workspace_name: str | None, role: str
) -> Membership:
    foundation = None
    if workspace_id:
        foundation = await get_foundation_progress(session, workspace_id)
        foundation.can_invite = foundation.can_invite and role == UserRole.COMPANY_ADMIN
    return Membership(
        role=role,
        workspace_id=workspace_id,
        workspace_name=workspace_name,
        foundation=foundation,
    )
