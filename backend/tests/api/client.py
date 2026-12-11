from httpx import ASGITransport, AsyncClient

from app.db.session import get_db
from app.main import app
from tests.db import run_in_rollback


def run_api(path, scenario):
    async def with_client(session):
        app.dependency_overrides[get_db] = lambda: session
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url=f"https://test/api/v1{path}"
            ) as api:
                await scenario(api, session)
        finally:
            app.dependency_overrides.clear()

    run_in_rollback(with_client)
