import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel

from app.core.config import settings
from app.services import ollama
from app.services.exceptions import AIServiceError

MESSAGES = [{"role": "user", "content": "Who is the company?"}]


class Company(BaseModel):
    name: str


@pytest.fixture
def fake_ollama(monkeypatch):
    """Answer with the given response or error, and keep the requests that were sent."""
    requests = []

    def answer_with(result):
        async def handle(transport, request):
            requests.append(request)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
        return requests

    return answer_with


def chat_response(content, done_reason="stop", **counts):
    return httpx.Response(
        200, json={"message": {"content": content}, "done_reason": done_reason, **counts}
    )


def test_settings_are_sent_to_ollama(fake_ollama, monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_URL", "http://ai.example.com:11434/")
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "my-model")
    monkeypatch.setattr(settings, "OLLAMA_API_KEY", "key")
    monkeypatch.setattr(settings, "OLLAMA_CONTEXT_TOKENS", 1234)
    requests = fake_ollama(chat_response(" Acme "))

    assert asyncio.run(ollama.generate_text(MESSAGES)) == "Acme"
    body = json.loads(requests[0].content)
    assert str(requests[0].url) == "http://ai.example.com:11434/api/chat"
    assert requests[0].headers["Authorization"] == "Bearer key"
    assert body["model"] == "my-model"
    assert body["messages"] == MESSAGES
    assert body["options"]["num_ctx"] == 1234
    assert body["options"]["num_predict"] <= 1234
    assert "format" not in body
    assert "shift" not in body


def test_loading_uses_the_same_options_as_the_chat(fake_ollama):
    requests = fake_ollama(chat_response("Acme"))
    asyncio.run(ollama.load_model())
    asyncio.run(ollama.generate_text(MESSAGES))
    load, chat = (json.loads(request.content) for request in requests)
    assert load["messages"] == []
    for key in ("model", "options", "keep_alive"):
        assert load[key] == chat[key]


def test_answer_is_returned_as_the_schema(fake_ollama):
    requests = fake_ollama(chat_response('{"name": "Acme"}'))
    assert asyncio.run(ollama.generate_object(MESSAGES, Company)) == Company(name="Acme")
    assert json.loads(requests[0].content)["format"] == Company.model_json_schema()


@pytest.mark.parametrize(
    "result",
    [
        chat_response('{"title": "Acme"}'),
        chat_response('{"name": "Ac', done_reason="length"),
        chat_response(
            '{"name": "Acme"}',
            prompt_eval_count=settings.OLLAMA_CONTEXT_TOKENS,
            eval_count=1,
        ),
        chat_response(""),
        httpx.Response(404, json={"error": "model not found"}),
        httpx.Response(200, text="<html>not ollama</html>"),
        httpx.ConnectError("refused"),
        httpx.ReadTimeout("slow"),
    ],
)
def test_every_failure_is_an_ai_service_error(fake_ollama, result):
    fake_ollama(result)
    with pytest.raises(AIServiceError):
        asyncio.run(ollama.generate_object(MESSAGES, Company))
