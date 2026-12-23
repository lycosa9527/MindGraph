"""WorkBuddy course-resource pack, host, and share-link helpers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from starlette.requests import Request
from starlette.testclient import TestClient

from routers.auth.dependencies import get_current_user_optional
from routers.core import course_resource_pages
from routers.core.course_resource_pages import router as course_pages_router
from services.infrastructure.http.feature_gate import feature_flag_gate
from services.library.course_resource_pack import (
    CoursePackError,
    unpack_course_upload,
)
from services.library.course_resource_serve import (
    app_open_url,
    clean_course_relative_path,
    course_site_content_security_policy,
)
from utils.auth.course_resource_host import (
    course_resource_hostname,
    is_course_resource_host_header,
)
from utils.auth.org_cos_storage import parse_course_resource_user_id
from utils.auth.school_public_host import RESERVED_SCHOOL_SUBDOMAINS


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_zip_with_index_css_js_and_sqlite_unpacks() -> None:
    """A WorkBuddy zip keeps relative assets and the sqlite file."""
    payload = _zip_bytes(
        {
            "site/index.html": b"<!DOCTYPE html><html><body>ok</body></html>",
            "site/app.js": b"console.log(1)",
            "site/style.css": b"body{margin:0}",
            "site/data.sqlite": b"SQLite format 3\x00",
        }
    )
    files = unpack_course_upload(payload, "lesson.zip")
    assert set(files) == {"index.html", "app.js", "style.css", "data.sqlite"}


def test_single_html_uploads_as_index() -> None:
    """A single HTML file becomes a one-file site."""
    files = unpack_course_upload(b"<!DOCTYPE html><html><body>hi</body></html>", "lesson.html")
    assert list(files) == ["index.html"]


def test_zip_without_index_is_rejected() -> None:
    """A zip without index.html is not a course site."""
    payload = _zip_bytes({"app.js": b"console.log(1)"})
    with pytest.raises(CoursePackError, match="index.html"):
        unpack_course_upload(payload, "lesson.zip")


def test_zip_slip_and_exe_are_rejected() -> None:
    """Unsafe paths and blocked types never unpack."""
    slip = _zip_bytes(
        {
            "index.html": b"<!DOCTYPE html><html><body>ok</body></html>",
            "../secret.txt": b"nope",
        }
    )
    with pytest.raises(CoursePackError, match="unsafe"):
        unpack_course_upload(slip, "lesson.zip")
    blocked = _zip_bytes(
        {
            "index.html": b"<!DOCTYPE html><html><body>ok</body></html>",
            "tool.exe": b"MZ",
        }
    )
    with pytest.raises(CoursePackError, match="blocked"):
        unpack_course_upload(blocked, "lesson.zip")


def test_course_host_is_reserved_and_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    """course.mindspringedu.com is reserved and recognized as the course host."""
    assert "course" in RESERVED_SCHOOL_SUBDOMAINS
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    assert course_resource_hostname() == "course.mindspringedu.com"
    assert is_course_resource_host_header("course.mindspringedu.com") is True
    assert is_course_resource_host_header("www.mindspringedu.com") is False


def test_course_relative_path_rejects_parent_segments() -> None:
    """Course file serving stays inside the unpacked site."""
    assert clean_course_relative_path("", "index.html") == "index.html"
    assert clean_course_relative_path("css/app.css", "index.html") == "css/app.css"
    assert clean_course_relative_path("../secret.txt", "index.html") is None
    assert "wasm-unsafe-eval" in course_site_content_security_policy()
    assert app_open_url("abcdEFGH12345678", "https://yannan.mindspringedu.com").endswith("/c/abcdEFGH12345678")


def test_course_resource_rls_is_owner_scoped() -> None:
    """List and edit stay on the owner; token open uses system mode."""
    text = Path("alembic/versions/rev_0214_library_course_resources.py").read_text(encoding="utf-8")
    assert "user_id = rls_current_user_id()" in text
    assert "rls_is_system_mode()" in text


def test_course_resource_cos_key_encodes_user_id() -> None:
    """Org storage attribution reads the owner id from the COS prefix."""
    prefix = "course-resources/mindgraph"
    key = "course-resources/mindgraph/42/abcd/index.html"
    assert parse_course_resource_user_id(key, prefix) == 42


def _pages_app() -> FastAPI:
    app = FastAPI()
    app.include_router(course_pages_router)
    return app


def test_anonymous_share_link_redirects_to_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unsigned visitors are sent to login with the share path preserved."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    app = _pages_app()

    async def _anonymous() -> None:
        return None

    app.dependency_overrides[get_current_user_optional] = _anonymous
    client = TestClient(app)
    token = "abcdEFGH12345678"
    response = client.get(f"/c/{token}", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/auth?redirect=%2Fc%2F{token}"


def test_signed_in_share_link_redirects_to_course_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """A signed-in viewer is handed to the course host with a one-time ticket."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    user = SimpleNamespace(id=7)
    row = SimpleNamespace(share_token="abcdEFGH12345678")

    async def _user() -> SimpleNamespace:
        return user

    app = _pages_app()
    app.dependency_overrides[get_current_user_optional] = _user
    with (
        patch(
            "routers.core.course_resource_pages.resource_by_share_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "routers.core.course_resource_pages.mint_course_handoff_ticket",
            AsyncMock(return_value="ticket-1"),
        ),
    ):
        client = TestClient(app)
        response = client.get(
            "/c/abcdEFGH12345678",
            headers={
                "host": "yannan.mindspringedu.com",
                "x-forwarded-proto": "https",
            },
            follow_redirects=False,
        )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("https://course.mindspringedu.com/enter?")
    assert "ticket=ticket-1" in location
    assert "token=abcdEFGH12345678" in location


def _gate_request(path: str) -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_course_share_when_disabled() -> None:
    """Share links stay hidden while FEATURE_AI_COURSE_RESOURCE is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=False),
    ):
        blocked = await feature_flag_gate(_gate_request("/c/abcdEFGH12345678"), call_next)
        allowed = await feature_flag_gate(_gate_request("/canvas"), call_next)
    assert blocked.status_code == 404
    assert allowed.status_code == 200
