"""
Exception handlers for MindGraph application.

Handles:
- Request validation errors (422)
- Client disconnect (caller closed connection early)
- HTTP exceptions
- General unhandled exceptions

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from typing import cast

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.requests import ClientDisconnect
from starlette.types import ExceptionHandler
from starlette.websockets import WebSocketDisconnect

from clients.dify_exceptions import DifyAPIError
from clients.dify_http_errors import dify_error_is_upstream_outage
from config.settings import config
from models import Messages, get_request_language
from services.admin.db_restore_gate import DatabaseRestoreInProgress
from services.infrastructure.http.client_abort import is_client_abort
from services.infrastructure.http.error_handler import (
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)
from services.infrastructure.http.llm_http_errors import should_record_http_exception
from services.monitoring.error_reporting import record_exception, record_failure
from services.utils.infra_outage_log import is_transient_connect_error, log_transient_failure
from utils.auth.user_daily_token_quota import daily_token_limit_message

logger = logging.getLogger(__name__)


class DiagramScreenshotError(Exception):
    """Headless diagram render did not finish in time."""


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Handle request validation errors (422 Unprocessable Entity).

    These occur when request body/parameters don't match the expected schema.
    Common causes: missing required fields, wrong data types, invalid formats.
    """
    path = getattr(request.url, "path", "") if request and request.url else ""

    # Extract validation errors
    errors = exc.errors() if hasattr(exc, "errors") else []
    error_details = []
    for error in errors:
        loc = error.get("loc", [])
        msg = error.get("msg", "")
        error_details.append(f"{'.'.join(str(x) for x in loc)}: {msg}")

    # Log at DEBUG level for common validation issues (expected client errors)
    # Log at WARNING level for unusual validation errors
    error_summary = "; ".join(error_details[:3])  # Show first 3 errors
    if len(error_details) > 3:
        error_summary += f" ... and {len(error_details) - 3} more"

    logger.debug("Request validation error on %s: %s", path, error_summary)

    return JSONResponse(
        status_code=422,
        content={
            "detail": error_details,
            "message": "Request validation failed. Please check your request parameters.",
        },
    )


async def client_disconnect_handler(request: Request, _exc: ClientDisconnect):
    """
    Incoming client closed the connection before the request body was fully read
    or while the response was being sent. Common under load tests or when callers
    time out; not an application bug.
    """
    path = getattr(request.url, "path", "") if request and request.url else ""
    logger.debug("Client disconnected (request aborted): %s", path)
    return Response(status_code=204)


async def http_exception_handler(request: Request, exc: HTTPException):
    """
    Handle HTTP exceptions.

    Returns FastAPI-standard format: {"detail": "error message"}
    This matches FastAPI's default HTTPException response format.
    """
    path = getattr(request.url, "path", "") if request and request.url else ""
    detail = exc.detail or ""

    # Suppress warnings for expected security checks:
    # 1. Admin access checks (403 on /api/auth/admin/* endpoints)
    #    The admin button ("后台") calls /api/auth/admin/stats to check admin status
    # 2. Token expiration checks (401 with "Invalid or expired token")
    #    Frontend periodically checks authentication status via /api/auth/me
    # 3. Request validation errors (400) - these are client errors, log at DEBUG
    # 4. Missing library pages/bookmarks (404) - expected when pages don't exist or bookmarks aren't created
    #    Frontend checks for bookmarks and may request pages that don't exist if total_pages is incorrect
    if exc.status_code == 403 and path.startswith("/api/auth/admin/"):
        logger.debug("HTTP %s: %s (expected admin check)", exc.status_code, exc.detail)
    elif exc.status_code == 401 and (
        "Invalid or expired token" in detail
        or "JWT token required" in detail
        or "No refresh token provided" in detail
        or "Authentication required" in detail
        or "Cannot determine user identity" in detail
        or "Session expired or invalidated" in detail
    ):
        logger.debug("HTTP %s: %s (expected auth check)", exc.status_code, exc.detail)
    elif exc.status_code == 400:
        # 400 Bad Request - usually client errors (invalid parameters, malformed requests)
        # Log at DEBUG level to reduce noise (these are expected client errors)
        logger.debug("HTTP %s on %s: %s", exc.status_code, path, exc.detail)
    elif exc.status_code == 429:
        # The limiter already logged the first rejection for this identifier.
        logger.debug("HTTP %s: %s", exc.status_code, exc.detail)
    elif exc.status_code == 402:
        # Thinking-coin balance is expected user state. The typed handler logs the same at info.
        logger.info("HTTP %s: %s", exc.status_code, exc.detail)
    elif exc.status_code == 404:
        # 404 Not Found - check if it's an expected case
        if path.startswith("/api/library/documents/") and "/pages/" in path:
            # Missing page image - may happen if total_pages is incorrect or file is missing
            logger.debug("HTTP %s: %s (page may not exist)", exc.status_code, exc.detail)
        elif path.startswith("/api/library/documents/") and "/bookmarks/" in path:
            # Missing bookmark - expected when checking if bookmark exists
            logger.debug("HTTP %s: %s (bookmark check)", exc.status_code, exc.detail)
        elif isinstance(detail, str) and detail in {
            "Client shell not set",
            "Canvas input mode not set",
        }:
            logger.debug("HTTP %s: %s (client bootstrap)", exc.status_code, exc.detail)
        else:
            # Other 404s - log at warning level
            logger.warning("HTTP %s: %s", exc.status_code, exc.detail)
    else:
        logger.warning("HTTP %s: %s", exc.status_code, exc.detail)
        if should_record_http_exception(exc.status_code, exc.detail):
            record_failure(
                source="application",
                component="http_exception",
                message=str(exc.detail),
                severity="error",
                exception_type="HTTPException",
                http_path=path,
                http_status=exc.status_code,
            )
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},  # Use "detail" to match FastAPI standard
    )


async def user_daily_token_cap_handler(request: Request, exc: UserDailyTokenCapExceededError):
    """Handle per-user daily token cap exceeded (429)."""
    path = getattr(request.url, "path", "") if request and request.url else ""
    accept_language = request.headers.get("Accept-Language", "") if request else ""
    lang = get_request_language(None, accept_language)
    detail = daily_token_limit_message(lang, exc.cap)
    logger.info("Daily token cap exceeded on %s: used=%s cap=%s", path, exc.used, exc.cap)
    return JSONResponse(status_code=429, content={"detail": detail})


async def dify_api_error_handler(request: Request, exc: DifyAPIError):
    """
    Map Dify Service API failures to HTTP responses.

    Registered on ``DifyAPIError`` (not ``Exception``) so FastAPI handles it inside
    ExceptionMiddleware. Upstream 502/503/504 during a Dify restart must not fall
    through to the generic handler, which logs a full traceback and uvicorn then
    logs it again as an ASGI crash.
    """
    path = getattr(request.url, "path", "") if request and request.url else ""
    language_header = request.headers.get("x-language") if request else None
    accept_language = request.headers.get("accept-language") if request else None
    lang = get_request_language(language_header, accept_language)
    status = exc.status_code if isinstance(exc.status_code, int) else 502

    # 401/403 here are Dify app-key failures. Returning them would look like a
    # MindGraph session expiry to the browser.
    if dify_error_is_upstream_outage(exc) or status in (401, 403):
        detail = Messages.error("ai_temporarily_unavailable", lang=lang)
        logger.warning(
            "Dify upstream unavailable on %s: HTTP %s %s",
            path,
            status,
            exc.message,
        )
        return JSONResponse(status_code=503, content={"detail": detail})

    if not 400 <= status < 600:
        status = 502
    logger.warning("Dify API error on %s: HTTP %s %s", path, status, exc.message)
    return JSONResponse(status_code=status, content={"detail": exc.message})


async def thinking_coin_insufficient_handler(request: Request, exc: ThinkingCoinInsufficientError):
    """Handle insufficient thinking coins for trial users (402)."""
    path = getattr(request.url, "path", "") if request and request.url else ""
    logger.info(
        "Thinking coin insufficient on %s: balance=%s cost=%s",
        path,
        exc.balance,
        exc.cost,
    )
    return JSONResponse(
        status_code=402,
        content={
            "detail": exc.user_message,
            "error_type": "thinking_coin_insufficient",
            "balance": exc.balance,
            "cost": exc.cost,
        },
    )


async def diagram_screenshot_handler(request: Request, exc: DiagramScreenshotError):
    """A timed-out diagram PNG is unavailable, not a critical outage."""
    path = getattr(request.url, "path", "") if request and request.url else ""
    logger.warning("Diagram screenshot unavailable on %s: %s", path, exc)
    record_exception(
        source="application",
        component="diagram_screenshot",
        exc=exc,
        severity="error",
        http_path=path,
        http_status=503,
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "Diagram image is not ready. Try again."},
    )


async def general_exception_handler(request: Request, exc: Exception):
    """Handle all unhandled exceptions"""
    exception_type = type(exc).__name__
    exception_message = str(exc)
    request_path = getattr(request.url, "path", "") if request and request.url else ""

    # BaseHTTPMiddleware can surface HTTPException into the catch-all instead of
    # FastAPI's HTTPException handler (e.g. auth checks in middleware).
    if isinstance(exc, HTTPException):
        return await http_exception_handler(request, exc)

    # BaseHTTPMiddleware raises this outside ExceptionMiddleware. ServerErrorMiddleware
    # calls this handler (registered on Exception), sends the response, then re-raises.
    # MindGraphFastAPI swallows that re-raise so Uvicorn does not log an ASGI crash.
    # The 204 must be decided here: otherwise this path records a critical RuntimeError.
    if isinstance(exc, WebSocketDisconnect) or is_client_abort(exc):
        logger.debug("Client disconnected (request aborted): %s", request_path)
        return Response(status_code=204)

    if isinstance(exc, DatabaseRestoreInProgress):
        return JSONResponse(
            status_code=503,
            content={"detail": "Database restore is in progress"},
            headers={"Retry-After": "5"},
        )

    if is_transient_connect_error(exc):
        log_transient_failure(
            logger,
            "http.infra",
            f"Request deferred; infrastructure unreachable on {request_path}",
            exc,
        )
        return JSONResponse(
            status_code=503,
            content={"detail": "Service temporarily unavailable. Please try again."},
        )

    logger.error("Unhandled exception: %s: %s", exception_type, exception_message, exc_info=True)

    record_exception(
        source="application",
        component="unhandled_exception",
        exc=exc,
        severity="critical" if _is_critical_exception(exception_type, exception_message) else "error",
        http_path=request_path,
        http_status=500,
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )

    error_response = {"error": "An unexpected error occurred. Please try again later."}

    # Add debug info in development mode
    if config.debug:
        error_response["debug"] = str(exc)

    return JSONResponse(status_code=500, content=error_response)


def _is_critical_exception(exception_type: str, exception_message: str) -> bool:
    """
    Determine if an exception is critical enough to store at critical severity.

    Args:
        exception_type: Exception class name
        exception_message: Exception message

    Returns:
        True if critical, False otherwise
    """
    critical_exception_types = (
        "DatabaseError",
        "OperationalError",
        "IntegrityError",
        "ConnectionError",
        "TimeoutError",
        "MemoryError",
        "OSError",
        "SystemError",
        "RuntimeError",
    )

    critical_keywords = (
        "database",
        "corruption",
        "connection",
        "memory",
        "disk",
        "file system",
        "critical",
        "fatal",
    )

    if exception_type in critical_exception_types:
        return True

    message_lower = exception_message.lower()
    if any(keyword in message_lower for keyword in critical_keywords):
        return True

    return False


def setup_exception_handlers(app: FastAPI):
    """
    Register all exception handlers with the FastAPI application.
    """
    app.add_exception_handler(RequestValidationError, cast(ExceptionHandler, validation_exception_handler))
    app.add_exception_handler(ClientDisconnect, cast(ExceptionHandler, client_disconnect_handler))
    app.add_exception_handler(HTTPException, cast(ExceptionHandler, http_exception_handler))
    app.add_exception_handler(
        UserDailyTokenCapExceededError,
        cast(ExceptionHandler, user_daily_token_cap_handler),
    )
    app.add_exception_handler(
        ThinkingCoinInsufficientError,
        cast(ExceptionHandler, thinking_coin_insufficient_handler),
    )
    app.add_exception_handler(DifyAPIError, cast(ExceptionHandler, dify_api_error_handler))
    app.add_exception_handler(DiagramScreenshotError, cast(ExceptionHandler, diagram_screenshot_handler))
    app.add_exception_handler(Exception, cast(ExceptionHandler, general_exception_handler))
