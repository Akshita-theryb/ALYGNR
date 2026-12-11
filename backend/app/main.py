from fastapi import FastAPI

from app.api.errors import add_error_handlers
from app.api.v1.router import api_router
from app.core.config import settings

app = FastAPI(title=settings.PROJECT_NAME)

add_error_handlers(app)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
