import hmac

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

_hasher = PasswordHasher()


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
