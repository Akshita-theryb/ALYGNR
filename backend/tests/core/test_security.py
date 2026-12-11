import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.security import JWT_ALGORITHM, read_access_token, verify_mfa_code


def test_mfa_code_must_match_the_configured_code(monkeypatch):
    monkeypatch.setattr(settings, "MFA_CODE", "123456")
    assert verify_mfa_code("123456")
    assert not verify_mfa_code("654321")


def test_mfa_code_is_refused_when_none_is_configured(monkeypatch):
    monkeypatch.setattr(settings, "MFA_CODE", "")
    assert not verify_mfa_code("")


def test_access_token_without_a_session_is_refused():
    claims = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    token = jwt.encode(claims, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)
    assert read_access_token(token) is None
