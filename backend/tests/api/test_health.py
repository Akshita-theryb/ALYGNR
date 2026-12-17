from fastapi.testclient import TestClient

from app.main import app
from app.services.exceptions import AIServiceError
from tests.services.llm.fakes import FakeLLM

client = TestClient(app)


def test_health_check():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_llm_check_reports_a_missing_model(monkeypatch):
    async def missing():
        raise AIServiceError("The AI is not available right now.")

    monkeypatch.setattr("app.api.v1.endpoints.health.get_llm", lambda: FakeLLM(check=missing))
    assert client.get("/api/v1/health/llm").status_code == 503
    monkeypatch.setattr("app.api.v1.endpoints.health.get_llm", lambda: FakeLLM())
    assert client.get("/api/v1/health/llm").json() == {"status": "ok"}
