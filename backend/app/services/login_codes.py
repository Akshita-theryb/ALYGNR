import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_login_code, create_mfa_token, hash_login_code
from app.models import LoginCode
from app.services.exceptions import TooManyRequestsError


@dataclass
class CodeSent:
    mfa_token: str
    code: str


def _send_new_code(login_code: LoginCode, now: datetime) -> CodeSent:
    """Give the row a fresh code. Until email exists, the caller decides whether to show it."""
    code = create_login_code()
    login_code.code_hash = hash_login_code(code)
    login_code.sent_at = now
    login_code.expires_at = now + timedelta(minutes=settings.MFA_TOKEN_MINUTES)
    return CodeSent(create_mfa_token(login_code.user_id, login_code.id), code)


async def issue_code(session: AsyncSession, user_id: uuid.UUID) -> CodeSent:
    """Start the code step of a sign-in. Older unused codes stop working. The caller commits."""
    now = datetime.now(UTC)
    await session.execute(
        delete(LoginCode).where(LoginCode.user_id == user_id, LoginCode.expires_at < now)
    )
    await session.execute(
        update(LoginCode)
        .where(LoginCode.user_id == user_id, LoginCode.used_at.is_(None))
        .values(used_at=now)
    )
    login_code = LoginCode(id=uuid.uuid4(), user_id=user_id)
    sent = _send_new_code(login_code, now)
    session.add(login_code)
    await session.flush()
    return sent


async def find_open_code(
    session: AsyncSession, user_id: uuid.UUID, code_id: uuid.UUID
) -> LoginCode | None:
    """Return the code, locked, if it has not been used, replaced or expired."""
    return await session.scalar(
        select(LoginCode)
        .where(
            LoginCode.id == code_id,
            LoginCode.user_id == user_id,
            LoginCode.used_at.is_(None),
            LoginCode.expires_at > datetime.now(UTC),
        )
        .with_for_update()
    )


def code_matches(login_code: LoginCode, code: str) -> bool:
    return hmac.compare_digest(login_code.code_hash, hash_login_code(code))


def resend_code(login_code: LoginCode) -> CodeSent:
    """Replace the code with a new one, within the wait and the limit. The caller commits."""
    now = datetime.now(UTC)
    wait = login_code.sent_at + timedelta(seconds=settings.RESEND_CODE_SECONDS) - now
    if wait > timedelta(0):
        seconds = max(1, round(wait.total_seconds()))
        raise TooManyRequestsError(f"Wait {seconds} seconds before asking for a new code.")
    if login_code.resend_count >= settings.MAX_CODE_RESENDS:
        raise TooManyRequestsError("Too many new codes. Please sign in again.")
    login_code.resend_count += 1
    return _send_new_code(login_code, now)
