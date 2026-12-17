import asyncio

import pytest

from app.core.config import settings
from app.services.exceptions import AIServiceError
from app.services.llm.anthropic_provider import AnthropicProvider
from app.services.llm.ollama_provider import OllamaProvider
from app.services.llm.provider import close_llm, get_llm


@pytest.mark.parametrize(
    ("name", "provider_class"), [("ollama", OllamaProvider), ("anthropic", AnthropicProvider)]
)
def test_the_setting_picks_one_shared_provider(monkeypatch, name, provider_class):
    monkeypatch.setattr(settings, "LLM_PROVIDER", name)
    llm = get_llm()
    assert isinstance(llm, provider_class)
    assert get_llm() is llm
    asyncio.run(close_llm())
    assert get_llm() is not llm
    asyncio.run(close_llm())


@pytest.mark.parametrize(
    ("name", "missing"),
    [("ollama", "OLLAMA_MODEL"), ("ollama", "OLLAMA_URL"), ("anthropic", "ANTHROPIC_MODEL")],
)
def test_a_missing_setting_is_an_ai_service_error(monkeypatch, name, missing):
    monkeypatch.setattr(settings, "LLM_PROVIDER", name)
    monkeypatch.setattr(settings, missing, None)
    with pytest.raises(AIServiceError):
        get_llm()
