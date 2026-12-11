import logging
from typing import Any, Literal, TypedDict

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.exceptions import AIServiceError

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 5


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


async def generate_text(messages: list[ChatMessage]) -> str:
    """Send the conversation to the model and return its answer."""
    return await _chat(messages)


async def generate_object[T: BaseModel](messages: list[ChatMessage], schema: type[T]) -> T:
    """Send the conversation to the model and return its answer as the given schema."""
    answer = await _chat(messages, schema.model_json_schema())
    try:
        return schema.model_validate_json(answer)
    except ValidationError as error:
        problems = error.errors(include_input=False, include_url=False)
        logger.warning("Ollama answer does not match %s: %s", schema.__name__, problems)
        raise AIServiceError("The AI gave an answer we could not read. Try again.") from None


async def check_model() -> None:
    """Raise AIServiceError unless the server is up and has the model. Does not load it."""
    await _post("/api/show", {"model": settings.OLLAMA_MODEL})


async def load_model() -> None:
    """Load the model into memory so the first question does not wait for it.

    A request without messages only loads the model. It sends the same options as
    the chat, because Ollama loads the model again when the context size differs.
    """
    await _post(
        "/api/chat",
        {
            "model": settings.OLLAMA_MODEL,
            "messages": [],
            "stream": False,
            "keep_alive": settings.OLLAMA_KEEP_ALIVE,
            "options": _options(),
        },
    )


def _options() -> dict[str, Any]:
    return {
        "temperature": settings.OLLAMA_TEMPERATURE,
        "top_p": settings.OLLAMA_TOP_P,
        "num_ctx": settings.OLLAMA_CONTEXT_TOKENS,
        "num_predict": min(settings.OLLAMA_MAX_OUTPUT_TOKENS, settings.OLLAMA_CONTEXT_TOKENS),
    }


async def _chat(messages: list[ChatMessage], answer_format: dict[str, Any] | None = None) -> str:
    """Input that is too long fails instead of being silently cut by Ollama.

    Do not send "shift": False. Ollama reloads the model for it, which takes about a
    minute and also slows down other apps on the same server.
    """
    payload: dict[str, Any] = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "truncate": False,
        "think": settings.OLLAMA_THINK,
        "keep_alive": settings.OLLAMA_KEEP_ALIVE,
        "options": _options(),
    }
    if answer_format is not None:
        payload["format"] = answer_format

    data = await _post("/api/chat", payload)
    used_tokens = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
    if data.get("done_reason") == "length" or used_tokens >= settings.OLLAMA_CONTEXT_TOKENS:
        logger.warning("Ollama answer was cut off at the token limit")
        raise AIServiceError("The AI answer was too long to finish. Try again.")
    answer = (data.get("message") or {}).get("content", "").strip()
    if not answer:
        logger.warning("Ollama returned an empty answer")
        raise AIServiceError("The AI gave no answer. Try again.")
    return answer


async def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    headers = {}
    if settings.OLLAMA_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OLLAMA_API_KEY}"
    timeout = httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    try:
        async with httpx.AsyncClient(
            base_url=settings.OLLAMA_URL, headers=headers, timeout=timeout
        ) as client:
            response = await client.post(path, json=payload)
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        logger.warning("Ollama timed out on %s", path)
        raise AIServiceError("The AI took too long to answer. Try again.") from None
    except httpx.HTTPStatusError as error:
        logger.warning("Ollama returned %s: %s", error.response.status_code, error.response.text)
        raise AIServiceError("The AI is not available right now.") from None
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        logger.warning("Ollama request failed: %r", error)
        raise AIServiceError("The AI is not available right now.") from None
