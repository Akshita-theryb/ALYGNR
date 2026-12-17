from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import settings
from app.core.constants import REFRESH_REUSE_GRACE
from app.core.security import create_access_token, hash_password
from app.models import AuthSession, LoginCode, Role
from app.models.enums import UserRole
from app.services.auth_sessions import start_session
from app.services.workflow import start_or_resume_build
from tests.api.client import run_api as run_api_at
from tests.constants import PASSWORD, UNKNOWN_EMAIL, WRONG_PASSWORD
from tests.db import add_user, add_workspace, needs_database

pytestmark = needs_database


def run_api(scenario):
    run_api_at("/auth", scenario)


def wrong(code):
    return "000000" if code != "000000" else "111111"


async def add_admin(session):
    workspace = await add_workspace(session)
    user = await add_user(session, workspace, UserRole.COMPANY_ADMIN, hash_password(PASSWORD))
    return user, workspace


async def login(api, user, password=PASSWORD):
    return await api.post("/login", json={"email": user.email_id, "password": password})


async def verify(api, mfa_token, code, remember_me=None):
    body = {"mfa_token": mfa_token, "code": code}
    if remember_me is not None:
        body["remember_me"] = remember_me
    return await api.post("/verify-code", json=body)


async def enter_code(api, step, code=None, remember_me=None):
    """Answer the code step with the code from the response, unless another is given."""
    return await verify(api, step["mfa_token"], code or step["code"], remember_me)


async def get_me(api, token):
    return await api.get("/me", headers={"Authorization": f"Bearer {token}"})


def test_sign_in_shows_where_the_user_left_off():
    async def scenario(api, session):
        user, workspace = await add_admin(session)
        await start_or_resume_build(session, workspace.id, user.id)

        step = (await login(api, user)).json()
        assert (await get_me(api, step["mfa_token"])).status_code == 401

        access_token = (await enter_code(api, step)).json()["access_token"]
        me = (await get_me(api, access_token)).json()
        assert me["email"] == user.email_id
        assert me["memberships"][0]["role"] == "company_admin"
        assert me["memberships"][0]["foundation"]["current_step"] == "sources"
        assert user.last_login_at is not None

    run_api(scenario)


def test_wrong_password_and_unknown_email_look_the_same():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        refused = await login(api, user, WRONG_PASSWORD)
        unknown = await api.post("/login", json={"email": UNKNOWN_EMAIL, "password": PASSWORD})
        assert refused.status_code == unknown.status_code == 401
        assert refused.json() == unknown.json()
        assert user.fail_count == 1

    run_api(scenario)


def test_wrong_passwords_and_codes_together_lock_the_account():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        for _ in range(2):
            assert (await login(api, user, WRONG_PASSWORD)).status_code == 401
        step = (await login(api, user)).json()
        for _ in range(2):
            assert (await enter_code(api, step, wrong(step["code"]))).status_code == 401
        assert (await enter_code(api, step, wrong(step["code"]))).status_code == 429

        assert (await enter_code(api, step)).status_code == 429
        assert (await login(api, user)).status_code == 429

        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        await session.flush()
        step = (await login(api, user)).json()
        assert (await enter_code(api, step)).status_code == 200
        assert user.fail_count == 0
        assert user.locked_until is None

    run_api(scenario)


def test_bad_tokens_and_deactivated_users_are_refused(monkeypatch):
    async def scenario(api, session):
        user, _ = await add_admin(session)
        assert (await api.get("/me")).status_code == 401
        assert (await get_me(api, "not-a-token")).status_code == 401

        token = (await start_session(session, user.id)).access_token
        assert (await verify(api, token, "123456")).status_code == 401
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


async def sign_in(api, user, remember_me=None):
    step = (await login(api, user)).json()
    return await enter_code(api, step, remember_me=remember_me)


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
        auth_session.refreshed_at -= REFRESH_REUSE_GRACE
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


def has_expiry_date(response):
    cookie = response.headers["set-cookie"].lower()
    return "expires=" in cookie or "max-age=" in cookie


def lasts_about(auth_session, length):
    left = auth_session.expires_at - datetime.now(UTC)
    return length - timedelta(minutes=1) < left <= length


def test_remember_me_keeps_the_cookie_after_the_browser_closes():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        response = await sign_in(api, user, remember_me=True)
        assert has_expiry_date(response)
        auth_session = await session.scalar(select(AuthSession))
        assert auth_session.remember_me
        assert lasts_about(auth_session, timedelta(days=settings.REFRESH_TOKEN_DAYS))

        response = await refresh_with(api, response.cookies["refresh_token"])
        assert has_expiry_date(response)
        await session.refresh(auth_session)
        assert lasts_about(auth_session, timedelta(days=settings.REFRESH_TOKEN_DAYS))

    run_api(scenario)


def test_without_remember_me_the_session_is_short():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        for remember_me in (None, False):
            response = await sign_in(api, user, remember_me=remember_me)
            assert not has_expiry_date(response)
        sessions = (await session.scalars(select(AuthSession))).all()
        assert [s.remember_me for s in sessions] == [False, False]
        assert all(
            lasts_about(s, timedelta(hours=settings.SHORT_SESSION_HOURS)) for s in sessions
        )

        response = await refresh_with(api, response.cookies["refresh_token"])
        assert response.status_code == 200
        assert not has_expiry_date(response)

    run_api(scenario)


def test_short_sessions_also_stop_at_the_maximum():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        token = (await sign_in(api, user)).cookies["refresh_token"]
        auth_session = await session.scalar(select(AuthSession))
        auth_session.created_at = datetime.now(UTC) - timedelta(
            days=settings.SESSION_MAX_DAYS, minutes=-30
        )
        await session.flush()
        await refresh_with(api, token)
        assert lasts_about(auth_session, timedelta(minutes=30))

    run_api(scenario)


def test_deleted_users_cannot_sign_in_or_keep_their_session():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        response = await sign_in(api, user)
        token = response.json()["access_token"]
        user.deleted_at = datetime.now(UTC)
        await session.flush()
        assert (await get_me(api, token)).status_code == 401
        assert (await refresh_with(api, response.cookies["refresh_token"])).status_code == 401
        assert (await login(api, user)).status_code == 401

    run_api(scenario)


def test_deleted_workspaces_and_roles_give_no_access():
    async def scenario(api, session):
        user, workspace = await add_admin(session)
        token = (await sign_in(api, user)).json()["access_token"]
        build_url = f"https://test/api/v1/workspaces/{workspace.id}/foundation/build"
        headers = {"Authorization": f"Bearer {token}"}
        assert (await api.post(build_url, headers=headers)).status_code == 200

        workspace.deleted_at = datetime.now(UTC)
        await session.flush()
        assert (await get_me(api, token)).json()["memberships"] == []
        assert (await api.post(build_url, headers=headers)).status_code == 403

        workspace.deleted_at = None
        role = await session.scalar(select(Role).where(Role.name == UserRole.COMPANY_ADMIN))
        role.deleted_at = datetime.now(UTC)
        await session.flush()
        assert (await get_me(api, token)).json()["memberships"] == []
        assert (await api.post(build_url, headers=headers)).status_code == 403

    run_api(scenario)


async def resend(api, step):
    return await api.post("/resend-code", json={"mfa_token": step["mfa_token"]})


async def allow_resend_now(session):
    for login_code in (await session.scalars(select(LoginCode))).all():
        login_code.sent_at -= timedelta(seconds=settings.RESEND_CODE_SECONDS)
    await session.flush()


def test_each_sign_in_gets_its_own_code_that_works_once():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        first = (await login(api, user)).json()
        second = (await login(api, user)).json()
        assert first["resend_in"] == settings.RESEND_CODE_SECONDS
        assert first["expires_in"] == settings.MFA_TOKEN_MINUTES * 60
        assert {first["code"], second["code"]} <= {f"{n:06d}" for n in range(1_000_000)}
        stored = (await session.scalars(select(LoginCode.code_hash))).all()
        assert first["code"] not in stored and second["code"] not in stored

        assert (await enter_code(api, first)).status_code == 401
        assert (await enter_code(api, second)).status_code == 200
        assert (await enter_code(api, second)).status_code == 401

    run_api(scenario)


def test_an_expired_code_is_refused():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        step = (await login(api, user)).json()
        login_code = await session.scalar(select(LoginCode))
        login_code.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.flush()
        assert (await enter_code(api, step)).status_code == 401
        assert (await resend(api, step)).status_code == 401

    run_api(scenario)


def test_send_again_replaces_the_code_within_the_limits():
    async def scenario(api, session):
        user, _ = await add_admin(session)
        step = (await login(api, user)).json()
        too_soon = await resend(api, step)
        assert too_soon.status_code == 429
        assert "seconds before asking for a new code" in too_soon.json()["detail"]

        steps = [step]
        for _ in range(settings.MAX_CODE_RESENDS):
            await allow_resend_now(session)
            response = await resend(api, steps[-1])
            assert response.status_code == 200
            steps.append(response.json())
        await allow_resend_now(session)
        too_many = await resend(api, steps[-1])
        assert too_many.status_code == 429
        assert too_many.json()["detail"] == "Too many new codes. Please sign in again."

        latest = steps[-1]
        if step["code"] != latest["code"]:
            assert (await enter_code(api, latest, step["code"])).status_code == 401
        assert (await enter_code(api, latest)).status_code == 200

    run_api(scenario)


def test_the_code_is_hidden_when_it_is_not_shown_in_the_response(monkeypatch):
    async def scenario(api, session):
        user, _ = await add_admin(session)
        monkeypatch.setattr(settings, "SHOW_LOGIN_CODE", False)
        assert (await login(api, user)).json()["code"] is None

    run_api(scenario)
