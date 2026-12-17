import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.api.errors import add_error_handlers
from app.api.v1.router import api_router
from app.core.config import settings
from app.services.exceptions import AIServiceError
from app.services.llm.provider import close_llm, get_llm

logger = logging.getLogger("uvicorn.error")


async def load_ai_model() -> None:
    try:
        llm = get_llm()
        logger.info("Loading AI model %s from %s", llm.model, llm.name)
        await llm.load_model()
    except AIServiceError:
        logger.warning("AI model could not be loaded. See the warning above")
    else:
        logger.info("AI model %s is ready", llm.model)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the model in the background, so the API starts at once."""
    loading = asyncio.create_task(load_ai_model())
    yield
    loading.cancel()
    with suppress(asyncio.CancelledError):
        await loading
    await close_llm()


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

add_error_handlers(app)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
