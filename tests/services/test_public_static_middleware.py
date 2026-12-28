"""Public static path detection and auth middleware skip tests."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import PlainTextResponse, Response
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from services.infrastructure.http.exception_handlers import (
    general_exception_handler,
    http_exception_handler,
)
from services.utils.infra_outage_log import reset_infra_outage_log
from services.infrastructure.http.middleware import (
    SelectiveGZipMiddleware,
    auth_context_middleware,
    enforce_streaming_body_limit,
    gzip_skips_path,
    log_requests,
)
from services.infrastructure.utils.spa_handler import is_public_static_path


@pytest.mark.parametrize(
    "path",
    [
        "/assets/vendor-keyboard-BHem4BCl.js",
        "/assets/noto-sans-sc-chinese-simplified-400-normal-Ba7eOkfT.woff2",
        "/static/announcement_images/thumb.png",
        "/gallery/featured/foo.png",
        "/pdfjs/cmaps/GB-EUC-H.bcmap",
        "/pdfjs/wasm/openjpeg.wasm",
        "/favicon.svg",
        "/robots.txt",
        "/sitemap.xml",
        "/pwa-512x512.png",
        "/manifest.webmanifest",
        "/sw.js",
        "/workbox-abc123.js",
        "/health",
        "/healthz",
    ],
)
def test_is_public_static_path_true(path: str) -> None:
    """Test is public static path true."""
    assert is_public_static_path(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/api/auth/me",
        "/mindgraph",
        "/canvas",
        "/auth",
        "/",
    ],
)
def test_is_public_static_path_false_for_app_routes(path: str) -> None:
    """Test is public static path false for app routes."""
    assert is_public_static_path(path) is False


def _app_with_auth_middleware() -> FastAPI:
    """App with auth middleware."""
    app = FastAPI()
    app.middleware("http")(auth_context_middleware)

    @app.get("/assets/{name}")
    async def fake_asset(name: str) -> PlainTextResponse:
        return PlainTextResponse(f"asset:{name}")

    @app.get("/api/ping")
    async def api_ping() -> PlainTextResponse:
        return PlainTextResponse("pong")

    return app


def test_auth_middleware_skips_session_for_assets() -> None:
    """Test auth middleware skips session for assets."""
    app = _app_with_auth_middleware()
    resolve_mock = AsyncMock(return_value=None)
    with patch(
        "services.infrastructure.http.middleware.resolve_authenticated_user_optional",
        resolve_mock,
    ):
        client = TestClient(app)
        response = client.get("/assets/chunk-abc.js")
    assert response.status_code == 200
    resolve_mock.assert_not_called()


def test_auth_middleware_resolves_user_for_api() -> None:
    """Test auth middleware resolves user for api."""
    app = _app_with_auth_middleware()
    resolve_mock = AsyncMock(return_value=None)
    with patch(
        "services.infrastructure.http.middleware.resolve_authenticated_user_optional",
        resolve_mock,
    ):
        client = TestClient(app)
        response = client.get("/api/ping")
    assert response.status_code == 200
    resolve_mock.assert_called_once()


def _app_with_log_middleware() -> FastAPI:
    """App with log middleware."""
    app = FastAPI()
    app.middleware("http")(log_requests)

    @app.get("/assets/{name}")
    async def fake_asset(_name: str) -> PlainTextResponse:
        return PlainTextResponse("ok")

    @app.get("/api/ping")
    async def api_ping() -> PlainTextResponse:
        return PlainTextResponse("pong")

    @app.post("/api/generate_graph/stream")
    async def generate_graph_stream() -> PlainTextResponse:
        return PlainTextResponse("ok")

    return app


def test_log_requests_skips_debug_line_for_assets(caplog: pytest.LogCaptureFixture) -> None:
    """Test log requests skips debug line for assets."""
    caplog.set_level("DEBUG")
    client = TestClient(_app_with_log_middleware())
    client.get("/assets/chunk.js")
    assert not any("Request: GET /assets/" in record.message for record in caplog.records)


def test_log_requests_keeps_debug_line_for_api(caplog: pytest.LogCaptureFixture) -> None:
    """Test log requests keeps debug line for api."""
    caplog.set_level("DEBUG")
    client = TestClient(_app_with_log_middleware())
    client.get("/api/ping")
    assert any("Request: GET /api/ping" in record.message for record in caplog.records)


def test_log_requests_does_not_buffer_generate_graph_body() -> None:
    """Logging must not consume the body (avoids ClientDisconnect → 500)."""
    client = TestClient(_app_with_log_middleware())
    response = client.post(
        "/api/generate_graph/stream",
        json={"request_type": "autocomplete", "topic": "x"},
    )
    assert response.status_code == 200
    assert response.text == "ok"


@pytest.mark.asyncio
async def test_log_requests_never_reads_body() -> None:
    """Unit: log_requests must not call request.body()."""
    request = MagicMock()
    request.method = "POST"
    request.url = SimpleNamespace(path="/api/generate_graph/stream", query="")
    request.body = AsyncMock(return_value=b'{"request_type":"autocomplete"}')
    request.state = SimpleNamespace()
    call_next = AsyncMock(return_value=Response(status_code=200))

    response = await log_requests(request, call_next)

    assert response.status_code == 200
    request.body.assert_not_called()
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_enforce_streaming_body_limit_returns_204_on_client_disconnect() -> None:
    """Client abort while buffering a chunked body must not become a 500."""
    request = MagicMock()
    request.method = "POST"
    request.url = SimpleNamespace(path="/api/upload")
    request.headers = {}
    request.body = AsyncMock(side_effect=ClientDisconnect())
    call_next = AsyncMock()

    with patch(
        "services.infrastructure.http.middleware.max_request_body_size_for_path",
        return_value=1024,
    ):
        response = await enforce_streaming_body_limit(request, call_next)

    assert response.status_code == 204
    call_next.assert_not_called()


@pytest.mark.asyncio
async def test_general_exception_handler_treats_client_disconnect_as_204() -> None:
    """Safety net when ClientDisconnect escapes outer middleware into ServerErrorMiddleware."""
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/generate_graph/stream")
    request.state = SimpleNamespace(request_id=None)

    response = await general_exception_handler(request, ClientDisconnect())

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_general_exception_handler_treats_websocket_disconnect_as_204() -> None:
    """A client that drops a socket is not an application fault."""
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/ws/kitty/abc")
    request.state = SimpleNamespace(request_id=None)

    response = await general_exception_handler(request, WebSocketDisconnect())

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_general_exception_handler_reroutes_http_exception() -> None:
    """Middleware-raised HTTPException must not become an unhandled 500."""
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/auth/me")
    request.state = SimpleNamespace(request_id=None)
    request.headers = {}

    response = await general_exception_handler(
        request,
        HTTPException(status_code=401, detail="Invalid or expired token"),
    )

    assert response.status_code == 401
    assert response.body == b'{"detail":"Invalid or expired token"}'


@pytest.mark.asyncio
async def test_general_exception_handler_turns_connect_timeout_into_503(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A Redis/Postgres connect timeout is an outage, not an unhandled crash."""
    reset_infra_outage_log()
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/auth/me")
    request.state = SimpleNamespace(request_id=None)

    with caplog.at_level("WARNING"):
        response = await general_exception_handler(
            request,
            TimeoutError("Timeout connecting to server"),
        )
        again = await general_exception_handler(
            request,
            TimeoutError("Timeout connecting to server"),
        )

    assert response.status_code == 503
    assert again.status_code == 503
    warnings = [record.getMessage() for record in caplog.records if record.levelno >= 30]
    assert len(warnings) == 1
    assert "infrastructure unreachable" in warnings[0]
    assert all(record.exc_info is None for record in caplog.records if record.levelno >= 30)


@pytest.mark.asyncio
async def test_http_exception_handler_debugs_expected_bootstrap_404(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Missing client-shell state is expected and should not warn."""
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/auth/client-shell")
    request.state = SimpleNamespace(request_id=None)
    request.headers = {}

    with caplog.at_level("DEBUG"):
        response = await http_exception_handler(
            request,
            HTTPException(status_code=404, detail="Client shell not set"),
        )

    assert response.status_code == 404
    assert any("client bootstrap" in record.getMessage() for record in caplog.records)
    assert not any(record.levelno >= 30 and "Client shell not set" in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_http_exception_handler_debugs_rate_limit_429(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A 429 is already logged by the limiter and should not warn again."""
    request = MagicMock()
    request.url = SimpleNamespace(path="/api/mindmate/seminar/unread-summary")
    request.state = SimpleNamespace(request_id=None)
    request.headers = {}

    with caplog.at_level("DEBUG"):
        response = await http_exception_handler(
            request,
            HTTPException(status_code=429, detail="Too many requests."),
        )

    assert response.status_code == 429
    assert not any(record.levelno >= 30 and "Too many requests" in record.getMessage() for record in caplog.records)


def _app_with_selective_gzip() -> FastAPI:
    """Minimal app with SelectiveGZipMiddleware."""
    app = FastAPI()
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=10)

    @app.get("/text")
    async def text_payload() -> PlainTextResponse:
        return PlainTextResponse("x" * 2000)

    @app.get("/files/report.pdf")
    async def pdf_payload() -> Response:
        return Response(content=b"%PDF-1.4 " + (b"y" * 2000), media_type="application/pdf")

    @app.get("/api/mindmate/seminar/background-files/{file_id}/preview")
    async def seminar_preview_payload(file_id: str) -> Response:
        del file_id
        return Response(content=b"%PDF-1.4 " + (b"y" * 2000), media_type="application/pdf")

    return app


def test_selective_gzip_middleware_serves_compressible_response() -> None:
    """Non-PDF responses must not crash under SelectiveGZipMiddleware."""
    client = TestClient(_app_with_selective_gzip())
    response = client.get("/text", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.text == "x" * 2000


def test_selective_gzip_middleware_skips_pdf_paths() -> None:
    """PDF paths bypass GZip so range-friendly bodies stay uncompressed."""
    client = TestClient(_app_with_selective_gzip())
    response = client.get("/files/report.pdf", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers.get("content-encoding") is None
    assert response.content.startswith(b"%PDF-1.4")


def test_gzip_skips_seminar_preview_path() -> None:
    """Seminar preview URLs have no .pdf suffix but still return PDF bytes."""
    assert gzip_skips_path("/api/mindmate/seminar/background-files/abc/preview") is True
    assert gzip_skips_path("/api/mindmate/seminar/background-files/abc/content") is False


def test_gzip_skips_library_learning_sheet_file_path() -> None:
    """Saved learning-sheet downloads have no .pdf suffix but still return file bytes."""
    assert gzip_skips_path("/api/my-library/learning-sheets/abc/file") is True
    assert gzip_skips_path("/api/my-library/learning-sheets") is False


def test_selective_gzip_middleware_skips_seminar_preview() -> None:
    """Seminar Office/PDF preview must not be gzipped without Content-Encoding."""
    client = TestClient(_app_with_selective_gzip())
    response = client.get(
        "/api/mindmate/seminar/background-files/abc/preview",
        headers={"Accept-Encoding": "gzip"},
    )
    assert response.status_code == 200
    assert response.headers.get("content-encoding") is None
    assert response.content.startswith(b"%PDF-1.4")
