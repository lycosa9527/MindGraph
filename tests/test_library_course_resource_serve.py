"""Course-host cookie gate and file streaming."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from starlette.requests import Request

from services.library import course_resource_serve
from services.library.course_resource_handoff import COURSE_COOKIE_NAME
from services.library.course_resource_serve import handle_course_host_request


def _request(path: str, cookie: str = "", host: str = "course.mindspringedu.com") -> Request:
    headers = [(b"host", host.encode("ascii"))]
    if cookie:
        headers.append((b"cookie", f"{COURSE_COOKIE_NAME}={cookie}".encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 123),
        "server": (host, 443),
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_course_asset_requires_course_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    """Asset requests without the course cookie go back to the app share link."""
    monkeypatch.setattr(
        course_resource_serve,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    with patch(
        "services.library.course_resource_serve.course_session_payload",
        AsyncMock(return_value=None),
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
    row = SimpleNamespace(cos_prefix="7/site", entry_path="index.html")
    with (
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(return_value={"user_id": 7, "return_origin": "https://yannan.mindspringedu.com"}),
        ),
        patch(
            "services.library.course_resource_serve._resource_by_token",
            AsyncMock(return_value=row),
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
