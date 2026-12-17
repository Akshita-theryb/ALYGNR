import asyncio

import anthropic
import httpx2
import pytest

from app.core.config import settings
from app.services.exceptions import AIServiceError
from app.core.constants import ANTHROPIC_FALLBACK_BETA
from app.services.llm.anthropic_provider import AnthropicProvider
from tests.constants import ANTHROPIC_MODEL
from tests.services.llm.fakes import MESSAGES, Company, claude_response

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(error_class, status):
    response = httpx2.Response(status, request=REQUEST)
    return error_class("failed", response=response, body=None)


@pytest.fixture
def claude(monkeypatch):
    """Replace the API call with the given result, and keep what was sent."""
    sent = []

    def answer_with(result):
        provider = AnthropicProvider.from_settings()

        async def create(**request):
            sent.append(request)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(provider._client.beta.messages, "create", create)
        return provider, sent

    return answer_with


def test_request_uses_the_settings_and_fallback(claude, monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_EFFORT", "low")
    llm, sent = claude(claude_response(" Acme "))

    assert asyncio.run(llm.generate_text(MESSAGES, system="Be brief.")) == "Acme"
    request = sent[0]
    assert request["model"] == ANTHROPIC_MODEL
    assert request["messages"] == MESSAGES
    assert request["system"] == "Be brief."
    assert request["max_tokens"] == settings.ANTHROPIC_MAX_OUTPUT_TOKENS
    assert request["output_config"] == {"effort": "low"}
    assert request["betas"] == [ANTHROPIC_FALLBACK_BETA]
    assert request["fallbacks"] == "default"
    assert not {"temperature", "top_p", "top_k", "thinking"} & request.keys()


def test_answer_is_returned_as_the_schema(claude):
    llm, sent = claude(claude_response('{"name": "Acme"}'))
    assert asyncio.run(llm.generate_object(MESSAGES, Company)) == Company(name="Acme")
    answer_format = sent[0]["output_config"]["format"]
    assert answer_format["type"] == "json_schema"
    assert answer_format["schema"]["additionalProperties"] is False


@pytest.mark.parametrize(
    "result",
    [
        claude_response('{"title": "Acme"}'),
        claude_response('{"name": "Ac', stop_reason="max_tokens"),
        claude_response("", stop_reason="refusal", category="cyber"),
        claude_response(""),
        anthropic.APITimeoutError(request=REQUEST),
        anthropic.APIConnectionError(request=REQUEST),
        status_error(anthropic.AuthenticationError, 401),
        status_error(anthropic.NotFoundError, 404),
        status_error(anthropic.RateLimitError, 429),
        status_error(anthropic.InternalServerError, 500),
    ],
)
def test_every_failure_is_an_ai_service_error(claude, result):
    llm, _ = claude(result)
    with pytest.raises(AIServiceError):
        asyncio.run(llm.generate_object(MESSAGES, Company))
