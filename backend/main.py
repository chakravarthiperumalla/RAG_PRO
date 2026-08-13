"""Application factory: middleware, exception handlers, router mounting."""
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import auth as auth_routes
from app.api import chat as chat_routes
from app.api import dashboard as dashboard_routes
from app.api import documents as document_routes
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    setup_logging(settings.log_level)

    application = FastAPI(
        title="Resume & Job Description RAG Assistant",
        version="0.1.0",
        description="Answers questions about job fit, grounded strictly in uploaded documents.",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Attach a request id and log method, path, status, and duration."""
        request_id = uuid.uuid4().hex[:8]
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "%s %s %s -> %s (%dms)",
            request_id, request.method, request.url.path, response.status_code, elapsed_ms,
        )
        response.headers["X-Request-ID"] = request_id
        return response

    @application.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        logger.warning("%s: %s", exc.code, exc.message)
        return JSONResponse(status_code=exc.status_code, content={"error": exc.to_dict()})

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Map FastAPI/Starlette HTTPExceptions into the same envelope.

        Without this, anything raising HTTPException — including FastAPI's own
        404 and 405 responses — returns {"detail": ...} instead of the
        {"error": {...}} shape every other failure uses, so a client would need
        two parsers for one API.
        """
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"http_{exc.status_code}",
                    "message": str(exc.detail),
                    "details": {},
                }
            },
            headers=getattr(exc, "headers", None),
        )

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Return validation failures without echoing the submitted values.

        Pydantic puts the rejected value in each error's "input" key. On the
        register and login routes that value is the user's plaintext password,
        so a 422 would hand it straight back in the response body — and into
        any client-side error log. "input" and "ctx" are stripped for that
        reason; the field location and message are enough to fix a request.
        """
        safe_errors = [
            {key: value for key, value in error.items() if key not in {"input", "ctx"}}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "request_validation_error",
                    "message": "Request body or parameters are invalid.",
                    "details": {"errors": safe_errors},
                }
            },
        )

    @application.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An unexpected error occurred.",
                    "details": {},
                }
            },
        )

    @application.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok", "version": application.version}

    application.include_router(auth_routes.router)
    application.include_router(document_routes.router)
    application.include_router(chat_routes.router)
    application.include_router(dashboard_routes.router)

    return application


app = create_app()
