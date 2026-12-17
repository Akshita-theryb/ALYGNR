import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.exceptions import AIServiceError
from tests.services.llm.fakes import FakeLLM


async def never_finishes():
    await asyncio.Event().wait()


async def fails():
    raise AIServiceError("The AI is not available right now.")


@pytest.mark.parametrize("load_model", [never_finishes, fails])
def test_api_starts_while_the_model_is_loading_or_missing(monkeypatch, load_model):
    llm = FakeLLM(load=load_model)
    monkeypatch.setattr("app.main.get_llm", lambda: llm)
    monkeypatch.setattr("app.main.close_llm", llm.close)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
    assert llm.closed


def test_api_starts_when_the_ai_is_not_set_up(monkeypatch):
    def not_set_up():
        raise AIServiceError("The AI is not available right now.")

    monkeypatch.setattr("app.main.get_llm", not_set_up)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
