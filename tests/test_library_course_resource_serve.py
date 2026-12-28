"""Course-host cookie gate and file streaming."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from starlette.requests import Request

from services.library import course_resource_serve
from services.library.course_resource_handoff import COURSE_COOKIE_NAME
from services.library.course_resource_serve import handle_course_host_request


def _request(
    path: str,
    cookie: str = "",
    host: str = "course.mindspringedu.com",
    method: str = "GET",
    body: bytes = b"",
    origin: str = "",
) -> Request:
    headers = [(b"host", host.encode("ascii"))]
    if cookie:
        headers.append((b"cookie", f"{COURSE_COOKIE_NAME}={cookie}".encode("ascii")))
    if origin:
        headers.append((b"origin", origin.encode("ascii")))
    if body:
        headers.append((b"content-type", b"application/x-www-form-urlencoded"))
        headers.append((b"content-length", str(len(body)).encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 123),
        "server": (host, 443),
    }

    async def _receive() -> dict[str, object]:
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, _receive)


@pytest.mark.asyncio
async def test_course_index_without_cookie_shows_login_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """The course host shows the grey login gate when the cookie is missing."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(return_value=None),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/"))
    assert response.status_code == 200
    body = bytes(response.body).decode("utf-8")
    assert "请登录后查看这份互动网页。" in body
    assert "/auth?redirect=%2Fc%2FabcdEFGH12345678" in body
    assert "background:transparent" in body
    assert "background:rgba(245,245,244,.5)" in body
    assert "toast-jump" in body
    assert "toast-ring-travel" in body


@pytest.mark.asyncio
async def test_course_asset_requires_course_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    """Asset requests without the course cookie go back to the app share link."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(return_value=None),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/app.js"))
    assert response.status_code == 303
    assert response.headers["location"] == "https://www.mindspringedu.com/c/abcdEFGH12345678"


@pytest.mark.asyncio
async def test_course_asset_streams_with_course_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    """A course-host cookie can read index.html and relative assets."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    row = SimpleNamespace(id="course-1", user_id=7, cos_prefix="7/site", entry_path="index.html")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(
                return_value={
                    "user_id": 7,
                    "return_origin": "https://yannan.mindspringedu.com",
                    "share_token": "abcdEFGH12345678",
                }
            ),
        ),
        patch(
            "services.library.course_resource_serve._resource_by_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "services.library.course_resource_serve.admit_course_viewer",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.library.course_resource_serve.read_course_file",
            AsyncMock(return_value=b"console.log(1)"),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/app.js", cookie="session-1"))
    assert response.status_code == 200
    assert response.body == b"console.log(1)"
    assert "javascript" in (response.media_type or "")


@pytest.mark.asyncio
async def test_course_host_refuses_disallowed_suffix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The course host serves only unpacked site file types."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    row = SimpleNamespace(id="course-1", user_id=7, cos_prefix="7/site", entry_path="index.html")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(
                return_value={
                    "user_id": 7,
                    "return_origin": "https://yannan.mindspringedu.com",
                    "share_token": "abcdEFGH12345678",
                }
            ),
        ),
        patch(
            "services.library.course_resource_serve._resource_by_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "services.library.course_resource_serve.admit_course_viewer",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.library.course_resource_serve.read_course_file",
            AsyncMock(return_value=b"MZ"),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/tool.exe", cookie="session-1"))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_course_cookie_cannot_open_a_different_share_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A course cookie minted for one share token cannot read another site."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://test.mindspringedu.com:9527")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(
                return_value={
                    "user_id": 7,
                    "return_origin": "https://test.mindspringedu.com:9527",
                    "share_token": "otherTOKEN12345678",
                }
            ),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/app.js", cookie="session-1"))
    assert response.status_code == 303
    assert response.headers["location"] == "https://test.mindspringedu.com/c/abcdEFGH12345678"
    assert ":9527" not in response.headers["location"]


@pytest.mark.asyncio
async def test_course_enter_rejects_ticket_in_the_query_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The course host accepts the handoff ticket only as a POST body."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    with patch(
        "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
        AsyncMock(return_value=(True, 1, "")),
    ):
        response = await handle_course_host_request(_request("/enter"))
    assert response.status_code == 405


@pytest.mark.asyncio
async def test_course_enter_sets_cookie_from_posted_ticket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A posted one-time ticket becomes the course-host cookie."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    row = SimpleNamespace(id="course-1", user_id=7, cos_prefix="7/site", entry_path="index.html")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.consume_course_handoff_ticket",
            AsyncMock(
                return_value={
                    "user_id": 7,
                    "return_origin": "https://yannan.mindspringedu.com",
                    "share_token": "abcdEFGH12345678",
                }
            ),
        ),
        patch(
            "services.library.course_resource_serve._resource_by_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "services.library.course_resource_serve.inspect_course_share",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.library.course_resource_serve.mint_course_session",
            AsyncMock(return_value="session-1"),
        ),
    ):
        response = await handle_course_host_request(
            _request(
                "/enter",
                method="POST",
                body=b"ticket=ticket-1&token=abcdEFGH12345678",
                origin="https://yannan.mindspringedu.com",
            )
        )
    assert response.status_code == 303
    assert response.headers["location"] == "/abcdEFGH12345678/"
    assert "mg_course=session-1" in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_course_host_lookup_failure_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A database error while opening a share token is 503, not a missing page."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(
                return_value={
                    "user_id": 7,
                    "return_origin": "https://yannan.mindspringedu.com",
                    "share_token": "abcdEFGH12345678",
                }
            ),
        ),
        patch(
            "services.library.course_resource_serve._resource_by_token",
            AsyncMock(side_effect=RuntimeError("course_resource_lookup_failed")),
        ),
    ):
        response = await handle_course_host_request(_request("/abcdEFGH12345678/", cookie="session-1"))
    assert response.status_code == 503


@pytest.mark.asyncio
async def test_course_enter_rejects_a_foreign_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /enter accepts tickets only from an allowed MindGraph app host."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    with patch(
        "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
        AsyncMock(return_value=(True, 1, "")),
    ):
        missing = await handle_course_host_request(
            _request(
                "/enter",
                method="POST",
                body=b"ticket=ticket-1&token=abcdEFGH12345678",
            )
        )
        forged = await handle_course_host_request(
            _request(
                "/enter",
                method="POST",
                body=b"ticket=ticket-1&token=abcdEFGH12345678",
                origin="https://evil.example",
            )
        )
    assert missing.status_code == 403
    assert forged.status_code == 403
