"""Signed lesson-segment URLs stay inside the HLS segment prefix."""

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.domain.auth import User
from routers.api import training_center_routes as routes
from services.features.training_center.cdn_media import course_cdn_csp_source, segment_cdn_url, type_a_digest
from services.infrastructure.http import middleware as middleware_module

_SEGMENT = "shared/training-center/lessons/7f3a1c2e-4b58-4d1a-9e60-a1c0de000101/chapter-01/seg00000.ts"
_KEY = "dimtm5evg50ijsx2hvuwyfoiu65"


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Mount the course router without a database."""
    app = FastAPI()
    app.include_router(routes.router, prefix="/certification/courses")
    app.dependency_overrides[routes.get_current_user] = lambda: User(id=23, role="teacher")
    monkeypatch.setattr(routes, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(routes, "system_rls_session", nullcontext)
    return TestClient(app, base_url="http://testserver/certification/courses/")


def test_type_a_matches_the_cdn_example() -> None:
    """The digest is the Type A string published for /test.jpg."""
    digest = type_a_digest("/test.jpg", 1582791032, "im1acp76sx9sdqe601v", _KEY)
    assert digest == "3fbb88382c9356b6faaf9d68c7b2ae3a"


def test_segment_url_signs_only_a_lesson_segment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quizzes, keys, the MP4, and other bucket prefixes are not signed."""
    monkeypatch.setenv("CDN_MEDIA_HOST", "media.mindspringedu.com")
    monkeypatch.setenv("CDN_MEDIA_AUTH_KEY", _KEY)
    url = segment_cdn_url(_SEGMENT, now=1582791032, rand="im1acp76sx9sdqe601v")
    assert url == (
        "https://media.mindspringedu.com/"
        f"{_SEGMENT}?sign=1582791032-im1acp76sx9sdqe601v-0-"
        + type_a_digest(f"/{_SEGMENT}", 1582791032, "im1acp76sx9sdqe601v", _KEY)
    )
    quality = _SEGMENT.replace("/seg00000.ts", "/720p/seg00012.ts")
    assert segment_cdn_url(quality, now=1, rand="ab") is not None
    for blocked in (
        _SEGMENT.replace(".ts", ".quiz.json"),
        _SEGMENT.replace("seg00000.ts", "enc.key"),
        _SEGMENT.replace("/seg00000.ts", ".mp4"),
        "documents/mindgraph/secret/seg00000.ts",
        "shared/training-center/catalog.json",
        _SEGMENT.replace("chapter-01", "covers"),
    ):
        with pytest.raises(ValueError):
            segment_cdn_url(blocked, now=1, rand="ab")


def test_segment_url_stays_empty_until_the_cdn_is_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing or illegal host or key keeps playback on this server."""
    monkeypatch.delenv("CDN_MEDIA_HOST", raising=False)
    monkeypatch.delenv("CDN_MEDIA_AUTH_KEY", raising=False)
    assert segment_cdn_url(_SEGMENT) is None
    assert course_cdn_csp_source() == ""
    monkeypatch.setenv("CDN_MEDIA_HOST", "media.mindspringedu.com")
    monkeypatch.setenv("CDN_MEDIA_AUTH_KEY", "short")
    assert segment_cdn_url(_SEGMENT) is None
    assert course_cdn_csp_source() == ""


def test_segment_route_redirects_and_offers_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """The player asks for JSON. A native player follows the redirect."""
    client = _client(monkeypatch)
    monkeypatch.setenv("CDN_MEDIA_HOST", "Media.MindSpringEdu.com")
    monkeypatch.setenv("CDN_MEDIA_AUTH_KEY", _KEY)
    monkeypatch.setattr(routes, "lesson_segment_object_key", AsyncMock(return_value=_SEGMENT))
    opened = AsyncMock()
    monkeypatch.setattr(routes, "open_segment_body", opened)
    path = "lessons/first/media/seg00000.ts"
    native = client.get(path, follow_redirects=False)
    assert native.status_code == 302
    assert native.headers["location"].startswith(f"https://media.mindspringedu.com/{_SEGMENT}?sign=")
    assert native.headers["cache-control"] == "private, no-store"
    player = client.get(path, headers={"Accept": "application/json"})
    assert player.status_code == 200
    assert player.json()["url"].startswith(f"https://media.mindspringedu.com/{_SEGMENT}?sign=")
    opened.assert_not_awaited()
    monkeypatch.setattr(routes, "lesson_segment_object_key", AsyncMock(return_value="documents/secret.mp4"))

    async def body(_key: str) -> object:
        """A stand-in body for an object the CDN must not sign."""
        return object()

    async def chunks(_handle: object):
        """The fallback stream when the object key is not a segment."""
        yield b"local"

    monkeypatch.setattr(routes, "open_segment_body", body)
    monkeypatch.setattr(routes, "iter_hls_body", chunks)
    refused = client.get(path, follow_redirects=False)
    assert refused.status_code == 200
    assert refused.content == b"local"


def test_vite_shell_names_the_course_cdn_host() -> None:
    """Local Vite CSP must name the segment host in connect-src and media-src."""
    html = (Path(__file__).resolve().parents[1] / "frontend" / "index.html").read_text(encoding="utf-8")
    assert html.count("https://media.mindspringedu.com") == 2


def test_segment_route_streams_when_the_player_asks_for_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed CDN fetch is retried as a same-origin byte stream."""
    client = _client(monkeypatch)
    monkeypatch.setenv("CDN_MEDIA_HOST", "media.mindspringedu.com")
    monkeypatch.setenv("CDN_MEDIA_AUTH_KEY", _KEY)
    monkeypatch.setattr(routes, "lesson_segment_object_key", AsyncMock(return_value=_SEGMENT))

    async def body(_key: str) -> object:
        return object()

    async def chunks(_handle: object):
        yield b"origin"

    monkeypatch.setattr(routes, "open_segment_body", body)
    monkeypatch.setattr(routes, "iter_hls_body", chunks)
    response = client.get(
        "lessons/first/media/seg00000.ts",
        headers={"X-MG-Segment-Source": "origin", "Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert response.content == b"origin"
    assert response.headers["content-type"].startswith("video/mp2t")


def test_segment_route_streams_when_cdn_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset CDN settings keep the segment body on this server."""
    client = _client(monkeypatch)
    monkeypatch.delenv("CDN_MEDIA_HOST", raising=False)
    monkeypatch.delenv("CDN_MEDIA_AUTH_KEY", raising=False)
    monkeypatch.setattr(routes, "lesson_segment_object_key", AsyncMock(return_value=_SEGMENT))

    async def body(_key: str) -> object:
        return object()

    async def chunks(_handle: object):
        yield b"segment"

    monkeypatch.setattr(routes, "open_segment_body", body)
    monkeypatch.setattr(routes, "iter_hls_body", chunks)
    response = client.get("lessons/first/media/seg00000.ts", headers={"Accept": "application/json"})
    assert response.status_code == 200
    assert response.content == b"segment"
    assert response.headers["content-type"].startswith("video/mp2t")


@pytest.mark.asyncio
async def test_page_policy_allows_the_segment_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """The lesson page may fetch and play the signed segment host."""
    monkeypatch.setenv("CDN_MEDIA_HOST", "media.mindspringedu.com")
    monkeypatch.setenv("CDN_MEDIA_AUTH_KEY", _KEY)
    request = MagicMock()
    request.url.scheme = "https"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}

    async def call_next(_request: object) -> MagicMock:
        return response

    with (
        patch.object(middleware_module, "is_https", return_value=False),
        patch.object(middleware_module, "config") as config,
        patch.object(middleware_module, "cos_showcase_enabled", return_value=False),
        patch.object(middleware_module, "cos_training_enabled", return_value=False),
        patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False),
    ):
        config.debug = False
        result = await middleware_module.add_security_headers(request, call_next)
    policy = result.headers["Content-Security-Policy"]
    assert "https://media.mindspringedu.com" in policy
    assert "media-src 'self' blob:" in policy
    assert "connect-src 'self' ws: wss: blob:" in policy
    assert policy.index("connect-src") < policy.index("https://media.mindspringedu.com")
    assert "https://media.mindspringedu.com" in policy.split("media-src", 1)[1]
