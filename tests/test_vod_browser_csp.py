"""Online-library uploads need vod2 and one-label COS hosts in connect-src."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from services.features.vod.browser_csp import (
    license_connect_origin,
    vod_browser_connect_sources,
    vod_browser_media_sources,
    vod_browser_script_sources,
)
from services.infrastructure.http import middleware as middleware_module
from services.infrastructure.http.security_csp import (
    NON_DOCUMENT_CONTENT_SECURITY_POLICY,
    content_type_is_json,
    response_uses_short_csp,
)

INDEX_HTML = Path(__file__).resolve().parents[1] / "frontend" / "index.html"


@pytest.fixture(autouse=True)
def course_cdn_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep this file on the CDN-off policy. A developer .env must not change it."""
    monkeypatch.delenv("CDN_MEDIA_HOST", raising=False)
    monkeypatch.delenv("CDN_MEDIA_AUTH_KEY", raising=False)


def test_vod_connect_sources_cover_upload_api_and_parks() -> None:
    """SDK control plane and the parks PrepareUploadUGC returned are listed."""
    sources = vod_browser_connect_sources()
    assert "https://vod2.qcloud.com" in sources.split()
    assert "https://vod2.dnsv1.com" in sources.split()
    assert "https://vodreport.qcloud.com" in sources.split()
    assert "https://playvideo.qcloud.com" in sources.split()
    assert "https://bkplayvideo.qcloud.com" in sources.split()
    assert "https://*.cos.ap-shanghai.myqcloud.com" in sources.split()
    assert "https://*.cos.ap-chongqing.myqcloud.com" in sources.split()
    assert "https://playvideo.vodplayvideo.net" in sources.split()
    assert "https://datacenter.live.tlivesource.com" in sources.split()
    assert "https://*.vod2.myqcloud.com" in sources.split()
    assert "https://*.vod-qcloud.com" in sources.split()
    assert "https://tcsdk.com" == vod_browser_script_sources()
    assert vod_browser_media_sources() == "https://*.vod2.myqcloud.com https://*.vod-qcloud.com"
    assert "https://*.myqcloud.com" not in sources.split()
    assert "http://*.cos.ap-chongqing.myqcloud.com" not in sources.split()
    plain = vod_browser_connect_sources(include_plain_http=True).split()
    assert "http://*.cos.ap-chongqing.myqcloud.com" in plain
    assert "http://*.cos.ap-chongqing.tencentcos.cn" in plain


def test_license_url_adds_its_https_origin() -> None:
    """A custom license host is connect-src; a non-https value is ignored."""
    sources = vod_browser_connect_sources("https://license.example.com/player/license")
    assert "https://license.example.com" in sources.split()
    assert license_connect_origin("http://license.example.com/x") == ""
    assert license_connect_origin("https://*.evil.com") == ""


def test_vite_index_csp_lists_vod_upload_hosts() -> None:
    """Dev meta CSP must match the server allowlist (Vite does not use the header)."""
    content = INDEX_HTML.read_text(encoding="utf-8")
    for origin in vod_browser_connect_sources(include_plain_http=True).split():
        assert origin in content
    assert vod_browser_script_sources() in content
    assert vod_browser_media_sources() in content


@pytest.mark.asyncio
async def test_forwarded_https_omits_plain_http_cos_hosts() -> None:
    """A TLS proxy reports scheme http. Login cookies must not gain http COS hosts."""
    request = MagicMock()
    request.url.scheme = "http"
    request.url.path = "/api/auth/login"
    request.state = SimpleNamespace(csp_nonce=None)
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = True
            mock_config.FEATURE_CLIP_TEACHING = True
            mock_config.TENCENT_VOD_LICENSE_URL = ""
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "https://*.cos.ap-chongqing.myqcloud.com" in csp
    assert "http://*.cos.ap-chongqing.myqcloud.com" not in csp
    assert "http://" not in csp


@pytest.mark.asyncio
async def test_json_login_response_uses_short_csp() -> None:
    """JSON login replies must not carry the document CSP.

    The browser ignores CSP on JSON. The SPA policy plus session cookies
    exceeds nginx's default 4KB upstream header buffer and becomes a 502.
    """
    request = MagicMock()
    request.url.scheme = "http"
    request.url.path = "/api/auth/login"
    request.state = SimpleNamespace(csp_nonce=None)
    response = MagicMock()
    response.headers = {"content-type": "application/json; charset=utf-8"}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = True
            mock_config.FEATURE_CLIP_TEACHING = True
            mock_config.TENCENT_VOD_LICENSE_URL = ""
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=True):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=True,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=True):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert csp == NON_DOCUMENT_CONTENT_SECURITY_POLICY
    assert "vod2" not in csp
    assert result.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" in result.headers


@pytest.mark.asyncio
async def test_sso_callback_redirect_uses_short_csp() -> None:
    """School SSO success is a cookie-bearing 303, not a document.

    The browser ignores CSP on the redirect and applies the policy from the
    next HTML page. The SPA policy plus six session cookies exceeds nginx's
    default 4KB upstream header buffer and becomes a 502.
    """
    request = MagicMock()
    request.url.scheme = "http"
    request.url.path = "/sso/gxzh/callback"
    request.state = SimpleNamespace(csp_nonce=None)
    response = MagicMock()
    response.status_code = 303
    response.headers = {"location": "/"}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = True
            mock_config.FEATURE_CLIP_TEACHING = True
            mock_config.TENCENT_VOD_LICENSE_URL = ""
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=True):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=True,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=True):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert csp == NON_DOCUMENT_CONTENT_SECURITY_POLICY
    assert "vod2" not in csp
    assert result.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" in result.headers


def test_json_media_types_include_rfc6839_suffix() -> None:
    """``application/json`` and structured ``+json`` types are JSON."""
    assert content_type_is_json("application/json; charset=utf-8")
    assert content_type_is_json("application/manifest+json")
    assert content_type_is_json("application/problem+json")
    assert not content_type_is_json("text/html; charset=utf-8")
    assert not content_type_is_json(None)


def test_short_csp_is_only_for_json_and_redirects() -> None:
    """HTML documents keep the page policy; JSON and 3xx do not."""
    assert response_uses_short_csp(content_type="application/json", status_code=200)
    assert response_uses_short_csp(content_type=None, status_code=303)
    assert response_uses_short_csp(content_type=None, status_code=302)
    assert not response_uses_short_csp(content_type="text/html; charset=utf-8", status_code=200)
    assert not response_uses_short_csp(content_type=None, status_code=200)


@pytest.mark.asyncio
async def test_html_document_keeps_page_csp() -> None:
    """The SPA shell still receives the document policy after login redirects."""
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/"
    request.url.port = 443
    request.headers = {"host": "www.mindspringedu.com"}
    request.state = SimpleNamespace(csp_nonce="pagenonce")
    response = MagicMock()
    response.status_code = 200
    response.headers = {"content-type": "text/html; charset=utf-8"}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = False
            mock_config.FEATURE_CLIP_TEACHING = False
            mock_config.TENCENT_VOD_LICENSE_URL = ""
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert csp != NON_DOCUMENT_CONTENT_SECURITY_POLICY
    assert "script-src 'self' 'nonce-pagenonce'" in csp
    assert "frame-ancestors 'none'" in csp


@pytest.mark.asyncio
async def test_direct_http_page_keeps_plain_http_cos_hosts() -> None:
    """Vite's http page still needs the plain-http COS hosts the uploader posts to."""
    request = MagicMock()
    request.url.scheme = "http"
    request.url.path = "/"
    request.state = SimpleNamespace(csp_nonce=None)
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = True
            mock_config.FEATURE_VOD = True
            mock_config.FEATURE_CLIP_TEACHING = False
            mock_config.TENCENT_VOD_LICENSE_URL = ""
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "http://*.cos.ap-chongqing.myqcloud.com" in csp


@pytest.mark.asyncio
async def test_production_csp_allows_vod_upload_when_feature_on() -> None:
    """FEATURE_VOD adds upload, play, script, and default media hosts."""
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/admin"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = True
            mock_config.TENCENT_VOD_LICENSE_URL = "https://license.vodplayvideo.net/x"
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "https://vod2.qcloud.com" in csp
    assert "https://*.cos.ap-shanghai.myqcloud.com" in csp
    assert "https://playvideo.vodplayvideo.net" in csp
    assert "https://tcsdk.com" in csp
    assert "media-src 'self' blob: https://*.vod2.myqcloud.com https://*.vod-qcloud.com;" in csp


@pytest.mark.asyncio
async def test_production_csp_allows_vod_upload_for_clip_teaching() -> None:
    """FEATURE_CLIP_TEACHING needs the same play hosts when the library flag is off."""
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/clip-teaching"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            mock_config.FEATURE_VOD = False
            mock_config.FEATURE_CLIP_TEACHING = True
            mock_config.TENCENT_VOD_LICENSE_URL = "https://license.vodplayvideo.net/x"
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "https://vod2.qcloud.com" in csp
    assert "https://tcsdk.com" in csp


@pytest.mark.asyncio
async def test_production_csp_omits_vod_hosts_when_feature_off() -> None:
    """A MagicMock config flag must not widen connect-src."""
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/admin"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=False):
                    with patch.object(
                        middleware_module,
                        "cos_auth_login_csp_enabled",
                        return_value=False,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "vod2.qcloud.com" not in csp
    assert "myqcloud.com" not in csp
    assert "tcsdk.com" not in csp
    assert "vodplayvideo.net" not in csp
