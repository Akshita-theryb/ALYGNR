import logging
from typing import Any, Self

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.core.constants import OLLAMA_CONNECT_TIMEOUT_SECONDS
from app.services.exceptions import AIServiceError
from app.services.llm.base import (
    TOO_LONG,
    TOO_SLOW,
    UNAVAILABLE,
    ChatMessage,
    LLMProvider,
    required_setting,
)

logger = logging.getLogger(__name__)


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, model: str, url: str) -> None:
        super().__init__(model)
        headers = {}
        if settings.OLLAMA_API_KEY:
            headers["Authorization"] = f"Bearer {settings.OLLAMA_API_KEY}"
        self._client = httpx.AsyncClient(
            base_url=url,
            headers=headers,
            timeout=httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS, connect=OLLAMA_CONNECT_TIMEOUT_SECONDS),
        )

    @classmethod
    def from_settings(cls) -> Self:
        return cls(
            model=required_setting("OLLAMA_MODEL", settings.OLLAMA_MODEL),
            url=required_setting("OLLAMA_URL", settings.OLLAMA_URL),
        )

    async def load_model(self) -> None:
        """A request without messages only loads the model.

        It sends the same options as the chat, because Ollama loads the model again
        when the context size differs.
        """
        await self._post(
            "/api/chat",
            {
                "model": self.model,
                "messages": [],
                "stream": False,
                "keep_alive": settings.OLLAMA_KEEP_ALIVE,
                "options": self._options(),
            },
        )

    async def check(self) -> None:
        await self._post("/api/show", {"model": self.model})

    async def close(self) -> None:
        await self._client.aclose()

    async def _complete(
        self, messages: list[ChatMessage], system: str | None, schema: type[BaseModel] | None
    ) -> str:
        """Input that is too long fails instead of being silently cut by Ollama.

        Do not send "shift": False. Ollama reloads the model for it, which takes about a
        minute and also slows down other apps on the same server.
        """
        conversation: list[dict[str, str]] = list(messages)
        if system:
            conversation.insert(0, {"role": "system", "content": system})
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": conversation,
            "stream": False,
            "truncate": False,
            "think": settings.OLLAMA_THINK,
            "keep_alive": settings.OLLAMA_KEEP_ALIVE,
            "options": self._options(),
        }
        if schema is not None:
            payload["format"] = schema.model_json_schema()

        data = await self._post("/api/chat", payload)
        used_tokens = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
        if data.get("done_reason") == "length" or used_tokens >= settings.OLLAMA_CONTEXT_TOKENS:
            logger.warning("Ollama answer was cut off at the token limit")
            raise AIServiceError(TOO_LONG)
        return self._non_empty((data.get("message") or {}).get("content", ""))

    def _options(self) -> dict[str, Any]:
        return {
            "temperature": settings.OLLAMA_TEMPERATURE,
            "top_p": settings.OLLAMA_TOP_P,
            "num_ctx": settings.OLLAMA_CONTEXT_TOKENS,
            "num_predict": min(settings.OLLAMA_MAX_OUTPUT_TOKENS, settings.OLLAMA_CONTEXT_TOKENS),
        }

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post(path, json=payload)
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException:
            logger.warning("Ollama timed out on %s", path)
            raise AIServiceError(TOO_SLOW) from None
        except httpx.HTTPStatusError as error:
            logger.warning("Ollama returned %s: %s", error.response.status_code, error.response.text)
            raise AIServiceError(UNAVAILABLE) from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
            logger.warning("Ollama request failed: %r", error)
            raise AIServiceError(UNAVAILABLE) from None
