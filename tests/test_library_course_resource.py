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
from services.infrastructure.utils.spa_handler import PublicStaticFiles
from utils.auth.course_resource_host import (
    allowed_app_origin,
    course_enter_caller_allowed,
    course_resource_hostname,
    course_resource_origin,
    is_course_resource_host_header,
    origin_for_public_url,
    sanitize_return_origin,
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


def test_zip_member_larger_than_budget_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """A zip member is rejected before it can expand past the unpacked budget."""
    monkeypatch.setattr("services.library.course_resource_pack.MAX_COURSE_UNPACKED_BYTES", 32)
    payload = _zip_bytes(
        {
            "index.html": b"<!DOCTYPE html><html><body>0123456789abcdef0123456789abcdef</body></html>",
        }
    )
    with pytest.raises(CoursePackError, match="too large"):
        unpack_course_upload(payload, "lesson.zip")


def test_zip_skips_notes_and_keeps_the_site() -> None:
    """A package zip can carry notes; unpack keeps the HTML site files."""
    payload = _zip_bytes(
        {
            "site/index.html": b"<!DOCTYPE html><html><body>ok</body></html>",
            "site/app.js": b"console.log(1)",
            "site/notes.md": b"# notes",
        }
    )
    files = unpack_course_upload(payload, "lesson.zip")
    assert set(files) == {"index.html", "app.js"}


def test_course_host_is_reserved_and_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    """course.mindspringedu.com is reserved and recognized as the course host."""
    assert "course" in RESERVED_SCHOOL_SUBDOMAINS
    assert "course-test" in RESERVED_SCHOOL_SUBDOMAINS
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    assert course_resource_hostname() == "course.mindspringedu.com"
    assert is_course_resource_host_header("course.mindspringedu.com") is True
    assert is_course_resource_host_header("www.mindspringedu.com") is False


def test_test_server_course_host_omits_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """The test host uses course-test and never appends the process bind port."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PORT", "9527")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://test.mindspringedu.com:9527")
    assert course_resource_hostname() == "course-test.mindspringedu.com"
    origin = course_resource_origin(https=True, port=9527)
    assert origin == "https://course-test.mindspringedu.com"
    assert ":9527" not in origin
    assert origin_for_public_url("https", "test.mindspringedu.com:9527") == ("https://test.mindspringedu.com")
    assert allowed_app_origin("https", "test.mindspringedu.com:9527") == "https://test.mindspringedu.com"
    assert allowed_app_origin("https", "evil.example") == ""
    assert sanitize_return_origin("https://evil.example") == ""
    assert course_enter_caller_allowed(origin="https://yannan.mindspringedu.com", referer="") is True
    assert course_enter_caller_allowed(origin="https://evil.example", referer="") is False
    assert course_enter_caller_allowed(origin="", referer="") is False
    assert course_enter_caller_allowed(origin="null", referer="") is False


def test_local_course_host_keeps_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """Local course.localhost still needs the bind port."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("PORT", "9527")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    assert course_resource_hostname() == "course.localhost"
    assert course_resource_origin(https=False, port=9527) == "http://course.localhost:9527"


def test_public_static_hides_local_course_files(tmp_path) -> None:
    """Unpacked local course files are not readable through /static."""
    public = PublicStaticFiles(directory=tmp_path)
    assert public.lookup_path("course_resources/7/site/index.html") == ("", None)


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


def test_anonymous_share_link_shows_login_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unsigned visitors see a grey login gate instead of the course site."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    app = _pages_app()

    async def _anonymous() -> None:
        return None

    app.dependency_overrides[get_current_user_optional] = _anonymous
    with patch(
        "routers.core.course_resource_pages.check_endpoint_rate_limit",
        AsyncMock(return_value=None),
    ):
        client = TestClient(app)
        token = "abcdEFGH12345678"
        response = client.get(f"/c/{token}", follow_redirects=False)
        english_browser = client.get(
            f"/c/{token}",
            headers={"Accept-Language": "en-US,en;q=0.9"},
            follow_redirects=False,
        )
        client.cookies.set("mg_ui_language", "zh-tw")
        chosen_tw = client.get(f"/c/{token}", follow_redirects=False)
        client.cookies.set("mg_ui_language", "en")
        chosen_en = client.get(f"/c/{token}", follow_redirects=False)
    assert response.status_code == 200
    assert "请登录后查看这份互动网页。" in response.text
    assert f"/auth?redirect=%2Fc%2F{token}" in response.text
    assert "background:transparent" in response.text
    assert "background:rgba(245,245,244,.5)" in response.text
    assert "toast-jump" in response.text
    assert "toast-ring-travel" in response.text
    assert "transform:translateY(-10px)" in response.text
    assert "请登录后查看这份互动网页。" in english_browser.text
    assert "請登入後查看這份互動網頁。" in chosen_tw.text
    assert "Sign in to view this interactive page." in chosen_en.text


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
    row = SimpleNamespace(id="course-1", share_token="abcdEFGH12345678")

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
            "routers.core.course_resource_pages.inspect_course_share",
            AsyncMock(return_value=None),
        ),
        patch(
            "routers.core.course_resource_pages.mint_course_handoff_ticket",
            AsyncMock(return_value="ticket-1"),
        ),
        patch(
            "routers.core.course_resource_pages.check_endpoint_rate_limit",
            AsyncMock(return_value=None),
        ),
    ):
        client = TestClient(app)
        response = client.get(
            "/c/abcdEFGH12345678",
            headers={
                "host": "yannan.mindspringedu.com:9527",
                "x-forwarded-proto": "https",
            },
            follow_redirects=False,
        )
    assert response.status_code == 200
    assert 'method="post"' in response.text
    assert 'action="https://course.mindspringedu.com/enter"' in response.text
    assert ":9527" not in response.text
    assert 'name="ticket" value="ticket-1"' in response.text
    assert 'name="token" value="abcdEFGH12345678"' in response.text
    assert "ticket=" not in response.text
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_test_server_share_link_redirects_without_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """A signed-in test-server viewer is handed to course-test without :9527."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PORT", "9527")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    user = SimpleNamespace(id=7)
    row = SimpleNamespace(id="course-1", share_token="abcdEFGH12345678")
    minted: dict[str, str] = {}

    async def _user() -> SimpleNamespace:
        return user

    async def _mint(*, user_id: int, share_token: str, return_origin: str) -> str:
        minted["return_origin"] = return_origin
        minted["share_token"] = share_token
        minted["user_id"] = str(user_id)
        return "ticket-1"

    app = _pages_app()
    app.dependency_overrides[get_current_user_optional] = _user
    with (
        patch(
            "routers.core.course_resource_pages.resource_by_share_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "routers.core.course_resource_pages.inspect_course_share",
            AsyncMock(return_value=None),
        ),
        patch(
            "routers.core.course_resource_pages.mint_course_handoff_ticket",
            _mint,
        ),
        patch(
            "routers.core.course_resource_pages.check_endpoint_rate_limit",
            AsyncMock(return_value=None),
        ),
    ):
        client = TestClient(app)
        response = client.get(
            "/c/abcdEFGH12345678",
            headers={
                "host": "test.mindspringedu.com:9527",
                "x-forwarded-proto": "https",
            },
            follow_redirects=False,
        )
    assert response.status_code == 200
    assert 'action="https://course-test.mindspringedu.com/enter"' in response.text
    assert ":9527" not in response.text
    assert minted["return_origin"] == "https://test.mindspringedu.com"


def test_forged_host_does_not_become_return_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """A forged Host header cannot steer the course handoff return origin."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    user = SimpleNamespace(id=7)
    row = SimpleNamespace(id="course-1", share_token="abcdEFGH12345678")
    minted: dict[str, str] = {}

    async def _user() -> SimpleNamespace:
        return user

    async def _mint(*, user_id: int, share_token: str, return_origin: str) -> str:
        minted["return_origin"] = return_origin
        minted["share_token"] = share_token
        minted["user_id"] = str(user_id)
        return "ticket-1"

    app = _pages_app()
    app.dependency_overrides[get_current_user_optional] = _user
    with (
        patch(
            "routers.core.course_resource_pages.resource_by_share_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "routers.core.course_resource_pages.inspect_course_share",
            AsyncMock(return_value=None),
        ),
        patch(
            "routers.core.course_resource_pages.mint_course_handoff_ticket",
            _mint,
        ),
        patch(
            "routers.core.course_resource_pages.check_endpoint_rate_limit",
            AsyncMock(return_value=None),
        ),
    ):
        client = TestClient(app)
        response = client.get(
            "/c/abcdEFGH12345678",
            headers={
                "host": "evil.example",
                "x-forwarded-proto": "https",
            },
            follow_redirects=False,
        )
    assert response.status_code == 200
    assert minted["return_origin"] == "https://www.mindspringedu.com"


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
