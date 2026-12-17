import asyncio
import json

import httpx
import pytest

from app.core.config import settings
from app.services.exceptions import AIServiceError
from app.services.llm.ollama_provider import OllamaProvider
from tests.constants import OLLAMA_MODEL, OLLAMA_URL
from tests.services.llm.fakes import MESSAGES, Company


@pytest.fixture
def ollama(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_API_KEY", None)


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


def run(scenario):
    async def with_provider():
        provider = OllamaProvider.from_settings()
        try:
            return await scenario(provider)
        finally:
            await provider.close()

    return asyncio.run(with_provider())


def chat_response(content, done_reason="stop", **counts):
    return httpx.Response(
        200, json={"message": {"content": content}, "done_reason": done_reason, **counts}
    )


def test_settings_are_sent_to_ollama(ollama, fake_ollama, monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_API_KEY", "key")
    monkeypatch.setattr(settings, "OLLAMA_CONTEXT_TOKENS", 1234)
    requests = fake_ollama(chat_response(" Acme "))

    answer = run(lambda llm: llm.generate_text(MESSAGES, system="Be brief."))

    assert answer == "Acme"
    body = json.loads(requests[0].content)
    assert str(requests[0].url) == f"{OLLAMA_URL}api/chat"
    assert requests[0].headers["Authorization"] == "Bearer key"
    assert body["model"] == OLLAMA_MODEL
    assert body["messages"] == [{"role": "system", "content": "Be brief."}, *MESSAGES]
    assert body["options"]["num_ctx"] == 1234
    assert body["options"]["num_predict"] <= 1234
    assert "format" not in body
    assert "shift" not in body


def test_loading_uses_the_same_options_as_the_chat(ollama, fake_ollama):
    requests = fake_ollama(chat_response("Acme"))

    async def load_then_ask(llm):
        await llm.load_model()
        await llm.generate_text(MESSAGES)

    run(load_then_ask)
    load, chat = (json.loads(request.content) for request in requests)
    assert load["messages"] == []
    for key in ("model", "options", "keep_alive"):
        assert load[key] == chat[key]


def test_answer_is_returned_as_the_schema(ollama, fake_ollama):
    requests = fake_ollama(chat_response('{"name": "Acme"}'))
    assert run(lambda llm: llm.generate_object(MESSAGES, Company)) == Company(name="Acme")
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
def test_every_failure_is_an_ai_service_error(ollama, fake_ollama, result):
    fake_ollama(result)
    with pytest.raises(AIServiceError):
        run(lambda llm: llm.generate_object(MESSAGES, Company))
