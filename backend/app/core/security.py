import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

_hasher = PasswordHasher()

JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def verify_mfa_code(code: str) -> bool:
    """Temporary: one shared code from .env, until codes are sent by email."""
    if not settings.MFA_CODE:
        return False
    return hmac.compare_digest(code.encode(), settings.MFA_CODE.encode())


def _encode(claims: dict[str, str], minutes: int) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {**claims, "iat": now, "exp": now + timedelta(minutes=minutes)},
        settings.JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def _decode(token: str, token_type: str, required: list[str]) -> dict[str, Any] | None:
    try:
        claims = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", *required]},
        )
    except jwt.InvalidTokenError:
        return None
    return claims if claims.get("type") == token_type else None


def create_mfa_token(user_id: uuid.UUID) -> str:
    return _encode({"sub": str(user_id), "type": "mfa"}, settings.MFA_TOKEN_MINUTES)


def read_mfa_token(token: str) -> uuid.UUID | None:
    claims = _decode(token, "mfa", ["sub"])
    return uuid.UUID(claims["sub"]) if claims else None


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    claims = {"sub": str(user_id), "sid": str(session_id), "type": "access"}
    return _encode(claims, settings.ACCESS_TOKEN_MINUTES)


def read_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Return the user id and session id."""
    claims = _decode(token, "access", ["sub", "sid"])
    return (uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"])) if claims else None


def create_refresh_secret() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_secret(secret: str) -> str:
    # The secret is long and random, so a fast hash is enough here.
    return hashlib.sha256(secret.encode()).hexdigest()
