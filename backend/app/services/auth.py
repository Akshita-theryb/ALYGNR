import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password, read_mfa_token, verify_password
from app.models import Role, User, UserWorkspaceRole, Workspace
from app.models.enums import UserRole
from app.schemas.auth import CurrentUser, Membership
from app.services.auth_sessions import SessionTokens, start_session
from app.services.exceptions import AccountLockedError, InvalidCredentialsError
from app.services.login_codes import (
    CodeSent,
    code_matches,
    find_open_code,
    issue_code,
    resend_code,
)
from app.services.workflow import get_foundation_progress

_UNKNOWN_USER_HASH = hash_password("unknown-user")
_SIGN_IN_EXPIRED = "Your sign-in expired. Please sign in again."


async def _get_user_for_update(
    session: AsyncSession, condition: ColumnElement[bool]
) -> User | None:
    return await session.scalar(select(User).where(condition, User.is_usable).with_for_update())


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


async def check_password(session: AsyncSession, email: str, password: str) -> CodeSent:
    """Step 1: check the password and create the code for step 2."""
    message = "The email or password is wrong."
    user = await _get_user_for_update(session, User.email_id == email)
    if user is None:
        await asyncio.to_thread(verify_password, password, _UNKNOWN_USER_HASH)
        raise InvalidCredentialsError(message)

    _check_lock(user)
    if not await asyncio.to_thread(verify_password, password, user.password_hash):
        await _record_failure(session, user, message)
    sent = await issue_code(session, user.id)
    await session.commit()
    return sent


async def _user_for_code_step(session: AsyncSession, mfa_token: str) -> tuple[User, uuid.UUID]:
    """Return the locked user and the id of their code, or refuse an expired sign-in."""
    ids = read_mfa_token(mfa_token)
    user = await _get_user_for_update(session, User.id == ids[0]) if ids else None
    if user is None:
        raise InvalidCredentialsError(_SIGN_IN_EXPIRED)
    _check_lock(user)
    return user, ids[1]


async def send_code_again(session: AsyncSession, mfa_token: str) -> CodeSent:
    user, code_id = await _user_for_code_step(session, mfa_token)
    login_code = await find_open_code(session, user.id, code_id)
    if login_code is None:
        raise InvalidCredentialsError(_SIGN_IN_EXPIRED)
    sent = resend_code(login_code)
    await session.commit()
    return sent


async def check_code(
    session: AsyncSession, mfa_token: str, code: str, remember_me: bool
) -> SessionTokens:
    """Step 2: check the 6-digit code and sign the user in. Each code works once."""
    user, code_id = await _user_for_code_step(session, mfa_token)
    login_code = await find_open_code(session, user.id, code_id)
    if login_code is None:
        raise InvalidCredentialsError(_SIGN_IN_EXPIRED)
    if not code_matches(login_code, code):
        await _record_failure(session, user, "That code is not right.")
    login_code.used_at = datetime.now(UTC)
    user.fail_count = 0
    user.last_login_at = datetime.now(UTC)
    tokens = await start_session(session, user.id, remember_me)
    await session.commit()
    return tokens


async def describe_user(session: AsyncSession, user: User) -> CurrentUser:
    rows = await session.execute(
        select(UserWorkspaceRole.workspace_id, Workspace.name, Role.name)
        .join(Role, Role.id == UserWorkspaceRole.role_id)
        .outerjoin(Workspace, Workspace.id == UserWorkspaceRole.workspace_id)
        .where(
            UserWorkspaceRole.user_id == user.id,
            Role.is_usable,
            or_(UserWorkspaceRole.workspace_id.is_(None), Workspace.is_usable),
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
