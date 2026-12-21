from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import get_logger, request_id_ctx

logger = get_logger("scanexp.errors")


class ProblemError(Exception):
    """Application exception serialized as RFC 7807 ProblemDetail."""

    def __init__(
        self,
        *,
        status_code: int,
        title: str,
        detail: str | None = None,
        code: str | None = None,
        error_type: str | None = None,
    ) -> None:
        super().__init__(detail or title)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.code = code
        self.error_type = error_type


def problem_response(
    *,
    status_code: int,
    title: str,
    detail: str | None = None,
    code: str | None = None,
    error_type: str | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "title": title,
        "status": status_code,
    }
    if error_type:
        body["type"] = error_type
    if detail:
        body["detail"] = detail
    if code:
        body["code"] = code
    req_id = request_id_ctx.get()
    if req_id:
        body["requestId"] = req_id
    if extra:
        body.update(extra)
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def handle_problem_error(_request: Request, exc: ProblemError) -> JSONResponse:
        return problem_response(
            status_code=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            code=exc.code,
            error_type=exc.error_type,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else None
        return problem_response(
            status_code=exc.status_code,
            title=detail or "HTTP error",
            detail=detail,
            code=f"http_{exc.status_code}",
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        return problem_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Request validation failed",
            detail="One or more fields in the request are invalid.",
            code="validation_error",
            extra={"errors": sanitized_errors},
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error(
            "Database error",
            extra={
                "fields": {
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": exc.__class__.__name__,
                }
            },
        )
        return problem_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Database unavailable",
            detail="The database service is temporarily unavailable. Please try again shortly.",
            code="database_unavailable",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server error",
            extra={"fields": {"path": request.url.path, "method": request.method}},
        )
        return problem_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            title="Internal server error",
            detail="An unexpected error occurred. Please try again later.",
            code="internal_error",
        )
