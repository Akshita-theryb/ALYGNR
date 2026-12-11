import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.api.errors import add_error_handlers
from app.api.v1.router import api_router
from app.core.config import settings
from app.services import ollama
from app.services.exceptions import AIServiceError

logger = logging.getLogger("uvicorn.error")


async def load_ai_model() -> None:
    logger.info("Loading AI model %s", settings.OLLAMA_MODEL)
    try:
        await ollama.load_model()
    except AIServiceError:
        logger.warning("AI model %s could not be loaded", settings.OLLAMA_MODEL)
    else:
        logger.info("AI model %s is ready", settings.OLLAMA_MODEL)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the model in the background, so the API starts without waiting for it."""
    loading = asyncio.create_task(load_ai_model())
    yield
    loading.cancel()
    with suppress(asyncio.CancelledError):
        await loading


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

add_error_handlers(app)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
