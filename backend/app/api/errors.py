from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.services.exceptions import (
    AccountLockedError,
    InvalidCredentialsError,
    NotAllowedError,
    WorkflowError,
)

STATUS_CODES = {
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    NotAllowedError: status.HTTP_403_FORBIDDEN,
    WorkflowError: status.HTTP_409_CONFLICT,
    AccountLockedError: status.HTTP_429_TOO_MANY_REQUESTS,
}


async def _handle_service_error(request: Request, error: Exception) -> JSONResponse:
    status_code = STATUS_CODES[type(error)]
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse({"detail": str(error)}, status_code=status_code, headers=headers)


def add_error_handlers(app: FastAPI) -> None:
    for error_type in STATUS_CODES:
        app.add_exception_handler(error_type, _handle_service_error)
