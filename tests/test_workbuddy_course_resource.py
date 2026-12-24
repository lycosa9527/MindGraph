"""WorkBuddy packing for 成果库 interactive pages."""

from __future__ import annotations

import base64
import json
import zipfile
from io import BytesIO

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


def test_course_share_token_from_path() -> None:
    """Course tokens survive a /c/ URL paste."""
    assert sanitize_course_share_token("abcdEFGH12345678") == "abcdEFGH12345678"
    assert sanitize_course_share_token("https://test.mindspringedu.com/c/abcdEFGH12345678") == "abcdEFGH12345678"
    assert sanitize_course_share_token("short") is None
