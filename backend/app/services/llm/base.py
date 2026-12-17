import logging
from abc import ABC, abstractmethod
from typing import ClassVar, Literal, Self, TypedDict

from pydantic import BaseModel, ValidationError

from app.services.exceptions import AIServiceError

logger = logging.getLogger(__name__)

UNAVAILABLE = "The AI is not available right now."
TOO_SLOW = "The AI took too long to answer. Try again."
TOO_LONG = "The AI answer was too long to finish. Try again."
UNREADABLE = "The AI gave an answer we could not read. Try again."
EMPTY = "The AI gave no answer. Try again."
DECLINED = "The AI could not answer this request."


class ChatMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class LLMProvider(ABC):
    """One way of calling a model. The app reaches it only through get_llm().

    A provider turns every failure into AIServiceError, so callers handle one error.
    """

    name: ClassVar[str]

    def __init__(self, model: str) -> None:
        self.model = model

    @classmethod
    @abstractmethod
    def from_settings(cls) -> Self:
        """Build the provider from .env, or raise AIServiceError if it is not set up."""

    async def generate_text(self, messages: list[ChatMessage], system: str | None = None) -> str:
        return await self._complete(messages, system, None)

    async def generate_object[T: BaseModel](
        self, messages: list[ChatMessage], schema: type[T], system: str | None = None
    ) -> T:
        answer = await self._complete(messages, system, schema)
        try:
            return schema.model_validate_json(answer)
        except ValidationError as error:
            problems = error.errors(include_input=False, include_url=False)
            logger.warning("%s answer does not match %s: %s", self.name, schema.__name__, problems)
            raise AIServiceError(UNREADABLE) from None

    async def load_model(self) -> None:
        """Get the model ready before the first question. Most providers need nothing."""

    @abstractmethod
    async def check(self) -> None:
        """Raise AIServiceError unless the provider can be reached and has the model."""

    async def close(self) -> None:
        """Release open connections when the app stops."""

    @abstractmethod
    async def _complete(
        self, messages: list[ChatMessage], system: str | None, schema: type[BaseModel] | None
    ) -> str:
        """Return the model's whole answer. With a schema, the answer is JSON for it."""

    def _non_empty(self, answer: str) -> str:
        answer = answer.strip()
        if not answer:
            logger.warning("%s returned an empty answer", self.name)
            raise AIServiceError(EMPTY)
        return answer


def required_setting(name: str, value: str | None) -> str:
    if not value:
        logger.warning("Set %s in .env to use the AI", name)
        raise AIServiceError(UNAVAILABLE)
    return value
