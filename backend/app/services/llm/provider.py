from functools import cache

from app.core.config import settings
from app.services.llm.anthropic_provider import AnthropicProvider
from app.services.llm.base import LLMProvider
from app.services.llm.ollama_provider import OllamaProvider

PROVIDERS: dict[str, type[LLMProvider]] = {
    OllamaProvider.name: OllamaProvider,
    AnthropicProvider.name: AnthropicProvider,
}


@cache
def get_llm() -> LLMProvider:
    """Return the provider named by LLM_PROVIDER, created once and shared by the app."""
    return PROVIDERS[settings.LLM_PROVIDER].from_settings()


async def close_llm() -> None:
    if get_llm.cache_info().currsize:
        await get_llm().close()
    get_llm.cache_clear()
