import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.exceptions import AIServiceError


async def never_finishes():
    await asyncio.Event().wait()


async def fails():
    raise AIServiceError("The AI is not available right now.")


@pytest.mark.parametrize("load_model", [never_finishes, fails])
def test_api_starts_while_the_model_is_loading_or_missing(monkeypatch, load_model):
    monkeypatch.setattr("app.services.ollama.load_model", load_model)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
