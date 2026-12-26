"""WorkBuddy packing for 成果库 interactive pages."""

from __future__ import annotations

import base64
import json
import zipfile
from io import BytesIO

from datetime import UTC, datetime, timedelta

import pytest

from services.library.course_resource_share_access import (
    course_share_expires_at,
    course_share_keeps_saved_link,
    course_share_update_body,
    course_share_viewer_cap,
)
from services.mcp.workbuddy_course_tools import course_share_origin, course_tool_result
from services.workbuddy.course_resource import pack_course_tool_upload
from services.workbuddy.library import sanitize_course_share_token


def test_pack_single_html_upload() -> None:
    """A single HTML page is uploaded as index.html."""
    packed, error = pack_course_tool_upload(html="<!DOCTYPE html><html><body>课</body></html>")
    assert error == ""
    assert packed is not None
    payload, filename, content_type = packed
    assert filename == "index.html"
    assert content_type == "text/html"
    assert "课".encode("utf-8") in payload


def test_pack_files_json_builds_zip_with_binary_asset() -> None:
    """A multi-file site becomes a zip the library upload API already unpacks."""
    files = {
        "index.html": "<!DOCTYPE html><html><body>ok</body></html>",
        "app.js": "console.log(1)",
        "logo.png": base64.b64encode(b"\x89PNG").decode("ascii"),
    }
    packed, error = pack_course_tool_upload(files_json=json.dumps(files, ensure_ascii=False))
    assert error == ""
    assert packed is not None
    payload, filename, content_type = packed
    assert filename == "course.zip"
    assert content_type == "application/zip"
    with zipfile.ZipFile(BytesIO(payload)) as archive:
        assert set(archive.namelist()) == {"index.html", "app.js", "logo.png"}
        assert archive.read("logo.png") == b"\x89PNG"


def test_pack_rejects_missing_index_and_unsafe_path() -> None:
    """A site without index.html, or with a parent path, is rejected."""
    missing, missing_error = pack_course_tool_upload(files_json=json.dumps({"app.js": "1"}))
    assert missing is None
    assert "need_index_html" in missing_error
    unsafe, unsafe_error = pack_course_tool_upload(
        files_json=json.dumps({"../index.html": "<!DOCTYPE html><html></html>"})
    )
    assert unsafe is None
    assert "unsafe_course_path" in unsafe_error


def test_course_share_presets_match_copy_link_dialog() -> None:
    """WorkBuddy share expiry uses the same 1/7/30/never presets as 复制链接."""
    now = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)
    assert course_share_expires_at("1d", now) == now + timedelta(days=1)
    assert course_share_expires_at("7d", now) == now + timedelta(days=7)
    assert course_share_expires_at("30d", now) == now + timedelta(days=30)
    assert course_share_expires_at("never", now) is None
    assert course_share_viewer_cap(0) == (None, "")
    assert course_share_viewer_cap(20) == (20, "")
    assert course_share_viewer_cap(10001) == (None, "invalid_share_viewers")


def test_course_share_origin_keeps_the_school_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """WorkBuddy share_url stays on the same school host as 复制链接."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    monkeypatch.setenv("SCHOOL_PUBLIC_DOMAIN", "mindspringedu.com")
    assert course_share_origin("yannan.mindspringedu.com") == "https://yannan.mindspringedu.com"
    assert course_share_origin("www.mindspringedu.com") == "https://www.mindspringedu.com"


def test_course_tool_result_shares_the_copy_link() -> None:
    """markdown_link is the durable share URL, not the WorkBuddy handoff."""
    result = course_tool_result(
        {
            "id": "course-1",
            "title": "课",
            "share_path": "/c/abcdEFGH12345678",
            "share_expires_at": "2026-12-26T04:00:00+00:00",
            "share_max_viewers": None,
            "share_viewer_count": 0,
        },
        open_url="https://test.mindspringedu.com/api/auth/embed/complete?handoff=x",
        origin="https://yannan.mindspringedu.com",
    )
    assert result["share_url"] == "https://yannan.mindspringedu.com/c/abcdEFGH12345678"
    assert result["markdown_link"] == f"[分享互动网页]({result['share_url']})"
    assert "handoff" not in result["markdown_link"]
    assert result["open_url"].endswith("handoff=x")


def test_share_course_resource_keeps_remaining_like_copy_link() -> None:
    """Omitting share fields keeps the saved expiry and viewer cap."""
    now = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)
    saved = (now + timedelta(days=5)).isoformat()
    body, error = course_share_update_body(
        saved_expires_at=saved,
        saved_max_viewers=20,
        share_expire="",
        share_max_viewers=-1,
        now=now,
    )
    assert error == ""
    assert body == {"share_expires_at": saved, "share_max_viewers": 20}
    assert course_share_keeps_saved_link("", -1, saved, now)


def test_share_course_resource_renews_an_expired_link() -> None:
    """An expired link with omitted fields renews to the 1-day default."""
    now = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)
    saved = (now - timedelta(hours=1)).isoformat()
    body, error = course_share_update_body(
        saved_expires_at=saved,
        saved_max_viewers=None,
        share_expire="",
        share_max_viewers=-1,
        now=now,
    )
    assert error == ""
    assert body == {
        "share_expires_at": (now + timedelta(days=1)).isoformat(),
        "share_max_viewers": None,
    }
    assert not course_share_keeps_saved_link("", -1, saved, now)


def test_share_course_resource_changes_only_passed_fields() -> None:
    """A passed expiry resets the clock. A passed viewer cap leaves expiry alone."""
    now = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)
    saved = (now + timedelta(days=5)).isoformat()
    expire_body, expire_error = course_share_update_body(
        saved_expires_at=saved,
        saved_max_viewers=20,
        share_expire="7d",
        share_max_viewers=-1,
        now=now,
    )
    viewers_body, viewers_error = course_share_update_body(
        saved_expires_at=saved,
        saved_max_viewers=20,
        share_expire="",
        share_max_viewers=0,
        now=now,
    )
    assert expire_error == ""
    assert expire_body == {
        "share_expires_at": (now + timedelta(days=7)).isoformat(),
        "share_max_viewers": 20,
    }
    assert viewers_error == ""
    assert viewers_body == {"share_expires_at": saved, "share_max_viewers": None}


def test_course_share_token_from_path() -> None:
    """Course tokens survive a /c/ URL paste."""
    assert sanitize_course_share_token("abcdEFGH12345678") == "abcdEFGH12345678"
    assert sanitize_course_share_token("https://test.mindspringedu.com/c/abcdEFGH12345678") == "abcdEFGH12345678"
    assert sanitize_course_share_token("short") is None
