"""Share-invite email copy and public origin."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from services.diagram_shares.invite_email import (
    diagram_type_label,
    invite_language,
    share_invite_copy,
    share_invite_origin,
)


def test_share_invite_copy_names_the_sharer_school_type_topic_and_link() -> None:
    """Chinese invite text includes welcome, sharer, school, type, topic, and URL."""
    subject, html, text = share_invite_copy(
        language="zh",
        sharer_name="王老师",
        school_name="远东二小",
        diagram_type="mind_map",
        diagram_title="光合作用",
        share_url="https://yannan.mindspringedu.com/l/AbCdEfGh2345",
        can_edit=True,
    )
    assert "欢迎" in subject
    assert "王老师 from 远东二小" in subject
    assert "王老师 from 远东二小" in text
    assert "（" not in text
    assert "远东二小" in text
    assert "思维导图" in text
    assert "光合作用" in text
    assert "欢迎使用 MindGraph" in html
    assert "https://yannan.mindspringedu.com/l/AbCdEfGh2345" in text
    assert "https://yannan.mindspringedu.com/l/AbCdEfGh2345" in html
    assert diagram_type_label("en", "circle_map") == "circle map"


def test_share_invite_copy_escapes_html_in_the_title() -> None:
    """A diagram title cannot inject markup into the HTML body."""
    _subject, html, _text = share_invite_copy(
        language="en",
        sharer_name="Ada",
        school_name="Demo School",
        diagram_type="mindmap",
        diagram_title="<script>alert(1)</script>",
        share_url="https://www.mindspringedu.com/l/AbCdEfGh2345",
        can_edit=False,
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "view" in html


def test_invite_language_prefers_the_recipient() -> None:
    """The recipient UI language wins when it is set."""
    assert invite_language("en", "zh") == "en"
    assert invite_language("zh-tw", "en") == "zh"
    assert invite_language(None, "zh") == "zh"


def test_share_invite_origin_keeps_a_school_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """A school Host header stays on that school origin on the production app."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [(b"host", b"yannan.mindspringedu.com")],
            "client": ("127.0.0.1", 123),
            "server": ("yannan.mindspringedu.com", 443),
        }
    )
    assert share_invite_origin(request) == "https://yannan.mindspringedu.com"


def test_share_invite_origin_ignores_school_host_on_the_test_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The test process keeps share mail on its own public origin."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://test.mindspringedu.com")
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [(b"host", b"yannan.mindspringedu.com")],
            "client": ("127.0.0.1", 123),
            "server": ("yannan.mindspringedu.com", 443),
        }
    )
    assert share_invite_origin(request) == "https://test.mindspringedu.com"
