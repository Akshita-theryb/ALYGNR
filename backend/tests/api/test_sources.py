import pytest
from sqlalchemy import select
from starlette.requests import ClientDisconnect

from app.core.config import settings
from app.models import FoundationBuild
from app.models.enums import BuildStep, UserRole
from app.services.auth_sessions import start_session
from app.services.workflow import move_to_step
from tests.api.client import run_api
from tests.constants import MAX_SOURCES
from tests.db import add_user, add_workspace, needs_database

pytestmark = needs_database


@pytest.fixture(autouse=True)
def upload_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    return tmp_path


def saved_files(upload_dir):
    return [path for path in upload_dir.rglob("*") if path.is_file()]


async def sign_in(api, session, role=UserRole.COMPANY_ADMIN, workspace=None):
    workspace = workspace or await add_workspace(session)
    user = await add_user(session, workspace, role)
    token = (await start_session(session, user.id)).access_token
    api.headers["Authorization"] = f"Bearer {token}"
    return f"/{workspace.id}", workspace


async def upload(api, base, content, name="deck.pdf"):
    return await api.post(f"{base}/sources/files", params={"file_name": name}, content=content)


async def add_link(api, base, url):
    return await api.post(f"{base}/sources/links", json={"url": url})


def test_links_and_files_are_there_after_coming_back(upload_dir):
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        first = (await api.post(f"{base}/foundation/build")).json()
        assert first["current_step"] == "sources"

        link = await add_link(api, base, "Example.com/about/")
        assert link.status_code == 201
        assert link.json()["url"] == "https://example.com/about"
        file = await upload(api, base, b"hello", "C:\\docs\\..\\Sales deck.pdf")
        assert file.json()["name"] == "Sales deck.pdf"
        assert file.json()["mime_type"] == "application/pdf"
        assert file.json()["size_bytes"] == 5
        assert [path.read_bytes() for path in saved_files(upload_dir)] == [b"hello"]

        again = (await api.post(f"{base}/foundation/build")).json()
        assert again["build_id"] == first["build_id"]
        names = [source["name"] for source in (await api.get(f"{base}/sources")).json()]
        assert sorted(names) == ["Sales deck.pdf", "example.com/about"]

        for source in (link, file):
            response = await api.delete(f"{base}/sources/{source.json()['id']}")
            assert response.status_code == 204
        assert (await api.get(f"{base}/sources")).json() == []
        assert saved_files(upload_dir) == []

    run_api("/workspaces", scenario)


@pytest.mark.parametrize(
    "url",
    [
        "not a link",
        "ftp://example.com",
        "javascript:alert(1)",
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://2130706433",
        "http://169.254.169.254/latest",
        "http://[::1]/",
        "https://user:pass@example.com",
    ],
)
def test_links_that_are_not_public_websites_are_refused(url):
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")
        assert (await add_link(api, base, url)).status_code == 400

    run_api("/workspaces", scenario)


def test_the_same_link_is_added_once():
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")
        linkedin = await add_link(api, base, "https://www.linkedin.com/company/x")
        assert linkedin.json()["type"] == "LinkedIn"
        assert (await add_link(api, base, "https://example.com/")).status_code == 201
        assert (await add_link(api, base, "http://EXAMPLE.com")).status_code == 409

    run_api("/workspaces", scenario)


def test_refused_uploads_leave_nothing_on_disk(upload_dir):
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")
        too_big = b"x" * (1024 * 1024 + 1)

        async def without_length():
            yield too_big

        assert (await upload(api, base, too_big)).status_code == 413
        assert (await upload(api, base, without_length())).status_code == 413
        assert (await upload(api, base, b"")).status_code == 400
        assert (await upload(api, base, b"x", "..")).status_code == 400
        assert saved_files(upload_dir) == []

    run_api("/workspaces", scenario)


def test_an_interrupted_upload_leaves_nothing_behind(upload_dir, monkeypatch):
    async def interrupted(request):
        yield b"half a file"
        raise ClientDisconnect

    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")
        monkeypatch.setattr("starlette.requests.Request.stream", interrupted)
        assert (await upload(api, base, b"x")).status_code == 400
        assert saved_files(upload_dir) == []
        assert (await api.get(f"{base}/sources")).json() == []

    run_api("/workspaces", scenario)


def test_sources_can_change_only_during_the_first_step(upload_dir, monkeypatch):
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        assert (await add_link(api, base, "example.com")).status_code == 409
        await api.post(f"{base}/foundation/build")
        monkeypatch.setattr(settings, "MAX_SOURCES", 1)
        link = (await add_link(api, base, "example.com")).json()
        assert (await upload(api, base, b"x")).status_code == 409

        monkeypatch.setattr(settings, "MAX_SOURCES", MAX_SOURCES)
        build = await session.scalar(select(FoundationBuild))
        move_to_step(build, BuildStep.ANALYSIS)
        await session.flush()
        assert (await upload(api, base, b"x")).status_code == 409
        assert (await api.delete(f"{base}/sources/{link['id']}")).status_code == 409
        assert saved_files(upload_dir) == []

    run_api("/workspaces", scenario)


def test_only_admins_of_the_company_can_use_it(upload_dir):
    async def scenario(api, session):
        base, workspace = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")
        link = (await add_link(api, base, "example.com")).json()

        other_base, _ = await sign_in(api, session)
        await api.post(f"{other_base}/foundation/build")
        assert (await api.get(f"{base}/sources")).status_code == 403
        assert (await upload(api, base, b"x")).status_code == 403
        assert (await api.delete(f"{other_base}/sources/{link['id']}")).status_code == 404

        await sign_in(api, session, UserRole.MEMBER, workspace)
        assert (await api.post(f"{base}/foundation/build")).status_code == 403

        del api.headers["Authorization"]
        assert (await upload(api, base, b"x")).status_code == 401
        assert saved_files(upload_dir) == []

    run_api("/workspaces", scenario)


def test_a_new_link_waits_to_be_read_and_names_the_platform():
    async def scenario(api, session):
        base, _ = await sign_in(api, session)
        await api.post(f"{base}/foundation/build")

        website = (await add_link(api, base, "acme.com")).json()
        instagram = (await add_link(api, base, "instagram.com/acme")).json()
        linkedin = (await add_link(api, base, "in.linkedin.com/company/acme")).json()

        types = [website["type"], instagram["type"], linkedin["type"]]
        assert types == ["Website", "Instagram", "LinkedIn"]
        assert website["status"] == "pending"
        assert website["read_summary"] is None and website["error_message"] is None

    run_api("/workspaces", scenario)
