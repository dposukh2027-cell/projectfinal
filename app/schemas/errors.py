import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(self, status_code: int, kind: str, message: str, retryable: bool = False, retry_after: int | None = None):
        self.status_code = status_code
        self.kind = kind
        self.message = message
        self.retryable = retryable
        self.retry_after = retry_after


def error_payload(kind: str, message: str, retryable: bool, request_id: str, **extra: Any) -> dict[str, Any]:
    result = {"kind": kind, "message": message, "retryable": retryable, "request_id": request_id}
    if extra.get("retry_after") is not None:
        result["retry_after"] = extra["retry_after"]
    return result


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return JSONResponse(status_code=exc.status_code, content={"error": error_payload(exc.kind, exc.message, exc.retryable, getattr(request.state, "request_id", "" ), retry_after=exc.retry_after)}, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, _: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": error_payload("validation_error", "Request validation failed", False, getattr(request.state, "request_id", ""))})

    @app.exception_handler(Exception)
    async def unexpected_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled application error", extra={"request_id": getattr(request.state, "request_id", ""), "event": "internal"})
        return JSONResponse(status_code=500, content={"error": error_payload("internal", "An unexpected error occurred", False, getattr(request.state, "request_id", ""))})
