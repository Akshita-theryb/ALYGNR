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
from app.core.constants import JWT_ALGORITHM, LOGIN_CODE_LENGTH, REFRESH_SECRET_BYTES

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_login_code() -> str:
    return str(secrets.randbelow(10**LOGIN_CODE_LENGTH)).zfill(LOGIN_CODE_LENGTH)


def hash_login_code(code: str) -> str:
    """Keyed, so a leaked table cannot be checked against all million codes."""
    return hmac.new(settings.JWT_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()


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


def create_mfa_token(user_id: uuid.UUID, code_id: uuid.UUID) -> str:
    claims = {"sub": str(user_id), "cid": str(code_id), "type": "mfa"}
    return _encode(claims, settings.MFA_TOKEN_MINUTES)


def read_mfa_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Return the user id and login code id."""
    claims = _decode(token, "mfa", ["sub", "cid"])
    return (uuid.UUID(claims["sub"]), uuid.UUID(claims["cid"])) if claims else None


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    claims = {"sub": str(user_id), "sid": str(session_id), "type": "access"}
    return _encode(claims, settings.ACCESS_TOKEN_MINUTES)


def read_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Return the user id and session id."""
    claims = _decode(token, "access", ["sub", "sid"])
    return (uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"])) if claims else None


def create_refresh_secret() -> str:
    return secrets.token_urlsafe(REFRESH_SECRET_BYTES)


def hash_refresh_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()
