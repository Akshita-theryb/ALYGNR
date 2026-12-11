from app.core.config import settings
from app.core.security import verify_mfa_code


def test_mfa_code_must_match_the_configured_code(monkeypatch):
    monkeypatch.setattr(settings, "MFA_CODE", "123456")
    assert verify_mfa_code("123456")
    assert not verify_mfa_code("654321")


def test_mfa_code_is_refused_when_none_is_configured(monkeypatch):
    monkeypatch.setattr(settings, "MFA_CODE", "")
    assert not verify_mfa_code("")
