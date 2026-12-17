import logging
from typing import Any, Self

import anthropic
from pydantic import BaseModel

from app.core.config import settings
from app.core.constants import ANTHROPIC_FALLBACK_BETA
from app.services.exceptions import AIServiceError
from app.services.llm.base import (
    DECLINED,
    TOO_LONG,
    TOO_SLOW,
    UNAVAILABLE,
    ChatMessage,
    LLMProvider,
    required_setting,
)

logger = logging.getLogger(__name__)


class AnthropicProvider(LLMProvider):
    """Claude through the Anthropic API.

    If the model declines a request for safety reasons, the API retries it on its
    default fallback model within the same call.
    """

    name = "anthropic"

    def __init__(self, model: str) -> None:
        super().__init__(model)
        self._client = anthropic.AsyncAnthropic(
            api_key=settings.ANTHROPIC_API_KEY or None,
            timeout=settings.ANTHROPIC_TIMEOUT_SECONDS,
        )

    @classmethod
    def from_settings(cls) -> Self:
        model = required_setting("ANTHROPIC_MODEL", settings.ANTHROPIC_MODEL)
        try:
            return cls(model)
        except anthropic.AnthropicError as error:
            logger.warning("Anthropic client could not start: %r", error)
            raise AIServiceError(UNAVAILABLE) from None

    async def check(self) -> None:
        await self._call(self._client.models.retrieve, self.model)

    async def close(self) -> None:
        await self._client.close()

    async def _complete(
        self, messages: list[ChatMessage], system: str | None, schema: type[BaseModel] | None
    ) -> str:
        output_config: dict[str, Any] = {"effort": settings.ANTHROPIC_EFFORT}
        if schema is not None:
            output_config["format"] = {
                "type": "json_schema",
                "schema": anthropic.transform_schema(schema),
            }
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": settings.ANTHROPIC_MAX_OUTPUT_TOKENS,
            "messages": messages,
            "output_config": output_config,
            "betas": [ANTHROPIC_FALLBACK_BETA],
            "fallbacks": "default",
        }
        if system:
            request["system"] = system

        response = await self._call(self._client.beta.messages.create, **request)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            logger.warning("Anthropic declined the request: %s", category)
            raise AIServiceError(DECLINED)
        if response.stop_reason == "max_tokens":
            logger.warning("Anthropic answer was cut off at the token limit")
            raise AIServiceError(TOO_LONG)
        return self._non_empty("".join(b.text for b in response.content if b.type == "text"))

    async def _call(self, method, *args, **kwargs):
        try:
            return await method(*args, **kwargs)
        except anthropic.APITimeoutError:
            logger.warning("Anthropic timed out")
            raise AIServiceError(TOO_SLOW) from None
        except anthropic.AuthenticationError:
            logger.warning("Anthropic rejected the API key. Check ANTHROPIC_API_KEY in .env")
            raise AIServiceError(UNAVAILABLE) from None
        except anthropic.NotFoundError:
            logger.warning("Anthropic has no model named %s", self.model)
            raise AIServiceError(UNAVAILABLE) from None
        except anthropic.RateLimitError:
            logger.warning("Anthropic rate limit reached after retries")
            raise AIServiceError(UNAVAILABLE) from None
        except anthropic.APIStatusError as error:
            logger.warning(
                "Anthropic returned %s (request %s): %s",
                error.status_code,
                error.request_id,
                error.message,
            )
            raise AIServiceError(UNAVAILABLE) from None
        except anthropic.AnthropicError as error:
            logger.warning("Anthropic request failed: %r", error)
            raise AIServiceError(UNAVAILABLE) from None
