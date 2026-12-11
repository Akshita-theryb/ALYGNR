from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models import AuthSession
from app.models.enums import UserRole
from app.services.auth_sessions import REUSE_GRACE, start_session
from app.services.workflow import start_or_resume_build
from tests.db import add_user, add_workspace, needs_database, run_in_rollback

pytestmark = needs_database

PASSWORD = "correct-password"
CODE = "123456"


@pytest.fixture(autouse=True)
def known_code(monkeypatch):
    monkeypatch.setattr(settings, "MFA_CODE", CODE)


def run_api(scenario):
    async def with_client(session):
        app.dependency_overrides[get_db] = lambda: session
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="https://test/api/v1/auth") as api:
                await scenario(api, session)
        finally:
            app.dependency_overrides.clear()

    run_in_rollback(with_client)


async def add_admin(session):
    workspace = await add_workspace(session)
    user = await add_user(session, workspace, UserRole.COMPANY_ADMIN, hash_password(PASSWORD))
    return user, workspace


async def login(api, user, password=PASSWORD):
    return await api.post("/login", json={"email": user.email_id, "password": password})


async def verify(api, mfa_token, code=CODE):
    return await api.post("/verify-code", json={"mfa_token": mfa_token, "code": code})


async def get_me(api, token):
    return await api.get("/me", headers={"Authorization": f"Bearer {token}"})


def test_sign_in_shows_where_the_user_left_off():
    async def scenario(api, session):
        user, workspace = await add_admin(session)
        await start_or_resume_build(session, workspace.id, user.id)

        mfa_token = (await login(api, user)).json()["mfa_token"]
        assert (await get_me(api, mfa_token)).status_code == 401

        access_token = (await verify(api, mfa_token)).json()["access_token"]
        me = (await get_me(api, access_token)).json()
        assert me["email"] == user.email_id
        assert me["memberships"][0]["role"] == "company_admin"
        assert me["memberships"][0]["foundation"]["current_step"] == "sources"
        assert user.last_login_at is not None

    run_api(scenario)


def test_wrong_password_and_unknown_email_look_the_same():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        wrong = await login(api, user, "wrong")
        unknown = await api.post(
            "/login", json={"email": "nobody@example.com", "password": "wrong"}
        )
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        assert user.fail_count == 1

    run_api(scenario)


def test_wrong_passwords_and_codes_together_lock_the_account():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        for _ in range(2):
            assert (await login(api, user, "wrong")).status_code == 401
        mfa_token = (await login(api, user)).json()["mfa_token"]
        for _ in range(2):
            assert (await verify(api, mfa_token, "000000")).status_code == 401
        assert (await verify(api, mfa_token, "000000")).status_code == 429

        assert (await verify(api, mfa_token)).status_code == 429
        assert (await login(api, user)).status_code == 429

        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        await session.flush()
        mfa_token = (await login(api, user)).json()["mfa_token"]
        assert (await verify(api, mfa_token)).status_code == 200
        assert user.fail_count == 0
        assert user.locked_until is None

    run_api(scenario)


def test_bad_tokens_and_deactivated_users_are_refused(monkeypatch):
    async def scenario(api, session):
        user, _ = await add_admin(session)
        assert (await api.get("/me")).status_code == 401
        assert (await get_me(api, "not-a-token")).status_code == 401

        token = (await start_session(session, user.id)).access_token
        assert (await verify(api, token)).status_code == 401
        assert (await get_me(api, token)).status_code == 200
        with monkeypatch.context() as patch:
            patch.setattr(settings, "ACCESS_TOKEN_MINUTES", -1)
            auth_session = await session.scalar(select(AuthSession))
            expired = create_access_token(user.id, auth_session.id)
        assert (await get_me(api, expired)).status_code == 401

        user.is_active = False
        await session.flush()
        assert (await get_me(api, token)).status_code == 401
        assert (await login(api, user)).status_code == 401

    run_api(scenario)


def test_alygnr_team_has_no_company():
    async def scenario(api, session):
        user = await add_user(session, None, UserRole.ALYGNR_TEAM)
        token = (await start_session(session, user.id)).access_token
        me = (await get_me(api, token)).json()
        assert me["memberships"] == [
            {
                "role": "alygnr_team",
                "workspace_id": None,
                "workspace_name": None,
                "foundation": None,
            }
        ]

    run_api(scenario)


async def sign_in(api, user):
    mfa_token = (await login(api, user)).json()["mfa_token"]
    return await verify(api, mfa_token)


async def refresh_with(api, refresh_token):
    api.cookies.clear()
    return await api.post("/refresh", headers={"Cookie": f"refresh_token={refresh_token}"})


def test_refresh_token_is_a_protected_cookie_and_not_in_the_body():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        response = await sign_in(api, user)
        assert "refresh_token" not in response.json()
        cookie = response.headers["set-cookie"].lower()
        for flag in ("httponly", "samesite=strict", "path=/api/v1/auth"):
            assert flag in cookie
        stored = await session.scalar(select(AuthSession.token_hash))
        assert stored not in response.cookies["refresh_token"]

    run_api(scenario)


def test_refresh_gives_new_tokens_and_an_old_one_ends_the_session():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        first = (await sign_in(api, user)).cookies["refresh_token"]
        response = await refresh_with(api, first)
        second = response.cookies["refresh_token"]
        access_token = response.json()["access_token"]
        assert second != first
        assert (await get_me(api, access_token)).status_code == 200

        # Straight after a refresh this is most likely a second tab.
        assert (await refresh_with(api, first)).status_code == 401
        assert (await get_me(api, access_token)).status_code == 200

        auth_session = await session.scalar(select(AuthSession))
        auth_session.refreshed_at -= REUSE_GRACE
        await session.flush()
        assert (await refresh_with(api, first)).status_code == 401
        assert (await get_me(api, access_token)).status_code == 401
        assert (await refresh_with(api, second)).status_code == 401

    run_api(scenario)


def test_refresh_stops_when_the_session_expires():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        token = (await sign_in(api, user)).cookies["refresh_token"]
        auth_session = await session.scalar(select(AuthSession))

        # Refreshing cannot extend a sign-in past the maximum.
        auth_session.created_at = datetime.now(UTC) - timedelta(days=settings.SESSION_MAX_DAYS - 1)
        await session.flush()
        token = (await refresh_with(api, token)).cookies["refresh_token"]
        assert auth_session.expires_at < datetime.now(UTC) + timedelta(days=1, minutes=1)

        auth_session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.flush()
        assert (await refresh_with(api, token)).status_code == 401
        assert (await refresh_with(api, "not-a-token")).status_code == 401
        api.cookies.clear()
        assert (await api.post("/refresh")).status_code == 401

    run_api(scenario)


def test_logout_ends_one_session_and_logout_all_ends_every_one():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        laptop = (await sign_in(api, user)).json()["access_token"]
        phone = (await sign_in(api, user)).json()["access_token"]

        assert (await api.post("/logout")).status_code == 204
        assert "refresh_token" not in api.cookies
        assert (await get_me(api, phone)).status_code == 401
        assert (await get_me(api, laptop)).status_code == 200

        tablet = (await sign_in(api, user)).json()["access_token"]
        headers = {"Authorization": f"Bearer {tablet}"}
        assert (await api.post("/logout-all", headers=headers)).status_code == 204
        assert (await get_me(api, laptop)).status_code == 401
        assert (await get_me(api, tablet)).status_code == 401

    run_api(scenario)
