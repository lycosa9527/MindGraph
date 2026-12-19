"""School-host OAuth return origin and ticket checks."""

from __future__ import annotations

from starlette.requests import Request

from services.auth.oauth.oauth_school_handoff import (
    oauth_return_origin_from_request,
    request_matches_return_origin,
    validated_oauth_return_origin,
)


def _request(host: str) -> Request:
    """Minimal ASGI request with a Host header."""
    return Request(
        {
            "type": "http",
            "asgi": {"spec_version": "2.3", "version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/api/auth/oauth/wechat/start",
            "raw_path": b"/api/auth/oauth/wechat/start",
            "query_string": b"",
            "headers": [(b"host", host.encode("ascii"))],
            "client": ("203.0.113.9", 9),
            "server": ("127.0.0.1", 9527),
        }
    )


def test_school_host_is_stored_as_return_origin() -> None:
    """A scan on yannan remembers that origin for the www callback."""
    assert oauth_return_origin_from_request(_request("yannan.mindspringedu.com")) == (
        "https://yannan.mindspringedu.com"
    )
    assert oauth_return_origin_from_request(_request("www.mindspringedu.com")) == ""
    assert oauth_return_origin_from_request(_request("test.mindspringedu.com")) == ""


def test_return_origin_rejects_open_redirects() -> None:
    """Only a bare https school origin is accepted."""
    assert validated_oauth_return_origin("https://yannan.mindspringedu.com") == ("https://yannan.mindspringedu.com")
    assert validated_oauth_return_origin("https://evil.example") == ""
    assert validated_oauth_return_origin("https://yannan.mindspringedu.com/phish") == ""
    assert validated_oauth_return_origin("http://yannan.mindspringedu.com") == ""


def test_handoff_requires_the_school_host() -> None:
    """The ticket is consumed only on the host named in the ticket."""
    origin = "https://yannan.mindspringedu.com"
    assert request_matches_return_origin(_request("yannan.mindspringedu.com"), origin) is True
    assert request_matches_return_origin(_request("www.mindspringedu.com"), origin) is False
