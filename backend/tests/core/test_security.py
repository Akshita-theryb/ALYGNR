import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.constants import JWT_ALGORITHM
from app.core.security import (
    create_login_code,
    create_mfa_token,
    hash_login_code,
    read_access_token,
    read_mfa_token,
)


def test_login_codes_are_six_random_digits_and_stored_only_as_a_keyed_hash():
    codes = {create_login_code() for _ in range(50)}
    assert all(len(code) == 6 and code.isdigit() for code in codes)
    assert len(codes) > 40
    code = codes.pop()
    assert hash_login_code(code) == hash_login_code(code)
    assert code not in hash_login_code(code)


def test_mfa_token_carries_the_user_and_the_code():
    user_id, code_id = uuid.uuid4(), uuid.uuid4()
    assert read_mfa_token(create_mfa_token(user_id, code_id)) == (user_id, code_id)
    assert read_mfa_token("not-a-token") is None


def test_access_token_without_a_session_is_refused():
    claims = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    token = jwt.encode(claims, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)
    assert read_access_token(token) is None
