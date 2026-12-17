from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.requests import ClientDisconnect

from app.services.exceptions import (
    AccountLockedError,
    AIServiceError,
    FileTooLargeError,
    InvalidCredentialsError,
    InvalidInputError,
    NotAllowedError,
    NotFoundError,
    TooManyRequestsError,
    WorkflowError,
)

STATUS_CODES = {
    InvalidInputError: status.HTTP_400_BAD_REQUEST,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    NotAllowedError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    WorkflowError: status.HTTP_409_CONFLICT,
    FileTooLargeError: status.HTTP_413_CONTENT_TOO_LARGE,
    AccountLockedError: status.HTTP_429_TOO_MANY_REQUESTS,
    TooManyRequestsError: status.HTTP_429_TOO_MANY_REQUESTS,
    AIServiceError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


async def _handle_service_error(request: Request, error: Exception) -> JSONResponse:
    status_code = STATUS_CODES[type(error)]
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse({"detail": str(error)}, status_code=status_code, headers=headers)


async def _handle_disconnect(request: Request, error: Exception) -> Response:
    """The user left during an upload, so nobody is there to read the answer."""
    return Response(status_code=status.HTTP_400_BAD_REQUEST)


def add_error_handlers(app: FastAPI) -> None:
    for error_type in STATUS_CODES:
        app.add_exception_handler(error_type, _handle_service_error)
    app.add_exception_handler(ClientDisconnect, _handle_disconnect)
