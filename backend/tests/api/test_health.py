from fastapi.testclient import TestClient

from app.main import app
from app.services.exceptions import AIServiceError

client = TestClient(app)


def test_health_check():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ollama_check_reports_a_missing_model(monkeypatch):
    async def missing():
        raise AIServiceError("The AI is not available right now.")

    monkeypatch.setattr("app.services.ollama.check_model", missing)
    assert client.get("/api/v1/health/ollama").status_code == 503
