"""Regression tests for security production hardening."""

import logging
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from jose import jwt
from starlette.responses import Response

from routers.auth.admin.api_keys import mask_api_key_for_display
from services.infrastructure.http import middleware as middleware_module
from services.infrastructure.security import production_secrets_guard as production_secrets_guard_module
from services.redis.session.redis_session_manager import RedisSessionManager
from utils.auth.config import JWT_ALGORITHM
from utils.auth import request_helpers
from utils.auth.connection_types import HttpOrWebSocket
from utils.auth.tokens import decode_access_token


@pytest.fixture(autouse=True)
def course_cdn_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep this file on the CDN-off policy. A developer .env must not change it."""
    monkeypatch.delenv("CDN_MEDIA_HOST", raising=False)
    monkeypatch.delenv("CDN_MEDIA_AUTH_KEY", raising=False)


@pytest.mark.asyncio
async def test_is_session_valid_fail_closed_on_redis_error() -> None:
    """Redis errors during session validation must deny access."""
    mgr = RedisSessionManager()
    with patch.object(mgr, "_use_redis", return_value=True):
        with patch(
            "services.redis.session.redis_session_manager.get_async_redis",
            return_value=AsyncMock(),
        ):
            with patch(
                "services.redis.session.redis_session_manager.AsyncRedisOps.get",
                new_callable=AsyncMock,
                side_effect=ConnectionError("redis down"),
            ):
                valid = await mgr.is_session_valid(user_id=1, token="jwt-token")

    assert valid is False


def test_mask_api_key_hides_plaintext() -> None:
    """Admin list responses must not expose full API keys."""
    masked = mask_api_key_for_display("sk-live-abcdef1234")
    assert masked.endswith("1234")
    assert "sk-live-abcdef" not in masked
    assert masked.count("*") >= 4


def test_decode_access_token_rejects_non_access_type() -> None:
    """Access-token decoder rejects refresh/other token types."""
    with patch("utils.auth.tokens.get_jwt_secret", return_value="x" * 32):
        token = jwt.encode(
            {"sub": "1", "type": "refresh", "exp": 9999999999},
            "x" * 32,
            algorithm=JWT_ALGORITHM,
        )
        with pytest.raises(HTTPException) as exc_info:
            decode_access_token(token)
        assert exc_info.value.status_code == 401


def test_decode_access_token_accepts_previous_secret() -> None:
    """Dual-verify window accepts tokens signed with the previous secret."""
    previous = "p" * 32
    current = "c" * 32
    token = jwt.encode(
        {"sub": "1", "type": "access", "exp": 9999999999},
        previous,
        algorithm=JWT_ALGORITHM,
    )
    with patch("utils.auth.tokens.get_jwt_secret", return_value=current):
        with patch("utils.auth.tokens.get_jwt_secret_previous", return_value=previous):
            payload = decode_access_token(token)
    assert payload["sub"] == "1"


def test_get_client_ip_websocket_ignores_spoofed_forwarded_without_trusted_proxy() -> None:
    """WebSocket IP resolution must not trust forwarded headers from untrusted peers."""
    websocket = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.10"),
        headers={"X-Forwarded-For": "198.51.100.1"},
    )
    with patch.object(request_helpers, "TRUSTED_PROXY_IPS", []):
        assert request_helpers.get_client_ip(cast(HttpOrWebSocket, websocket)) == "203.0.113.10"


def test_web_content_fetch_disables_redirects() -> None:
    """SSRF guard must not follow redirects after host validation."""
    source_path = Path(__file__).resolve().parents[1] / "services" / "knowledge" / "url_page_fetch.py"
    source = source_path.read_text(encoding="utf-8")
    assert "follow_redirects=False" in source


@pytest.mark.asyncio
async def test_add_security_headers_includes_hsts_on_https() -> None:
    """HTTPS responses must include Strict-Transport-Security."""
    request = MagicMock()
    request.url.scheme = "https"
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            result = await middleware_module.add_security_headers(request, _call_next)

    assert "Strict-Transport-Security" in result.headers
    assert "includeSubDomains" in result.headers["Strict-Transport-Security"]


@pytest.mark.asyncio
async def test_course_host_permissions_policy_blocks_microphone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uploaded course pages cannot prompt for the microphone."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/abcdEFGH12345678/"
    request.url.port = 443
    request.headers = {"host": "course.mindspringedu.com"}
    request.state = SimpleNamespace()
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            result = await middleware_module.add_security_headers(request, _call_next)

    assert result.headers["Permissions-Policy"] == ("microphone=(), camera=(), geolocation=(), payment=()")
    assert result.headers["Referrer-Policy"] == "no-referrer"


@pytest.mark.asyncio
async def test_course_handoff_keeps_origin_on_form_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The /c/ handoff must keep a real Origin on the cross-origin form POST."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.delenv("COURSE_RESOURCE_HOST", raising=False)
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/c/abcdEFGH12345678"
    request.url.port = 443
    request.headers = {"host": "test.mindspringedu.com"}
    request.state = SimpleNamespace()
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            result = await middleware_module.add_security_headers(request, _call_next)

    assert result.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


@pytest.mark.asyncio
async def test_production_csp_uses_nonce_when_request_state_has_nonce() -> None:
    """SPA shell responses with a nonce must drop 'unsafe-inline' from script-src."""
    request = MagicMock()
    request.url.scheme = "https"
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
    assert "script-src 'self' 'nonce-testnonce123'" in csp
    assert "script-src 'self' 'unsafe-inline'" not in csp
    assert "img-src 'self' data: https: blob:;" in csp
    assert "https://res.wx.qq.com" in csp
    assert "https://open.weixin.qq.com" in csp
    assert "https://long.open.weixin.qq.com" in csp
    assert "https://g.alicdn.com" in csp
    assert "https://login.dingtalk.com" in csp
    assert "worker-src 'self'" in csp
    assert "worker-src 'self' blob:" not in csp
    # Styles intentionally keep 'unsafe-inline' for runtime-injected Vue/Element Plus styles.
    assert "style-src 'self' 'unsafe-inline'" in csp
    assert "form-action 'self' https://openapi.alipay.com https://*.alipay.com " in csp
    assert "https://*.dl.alipaydev.com;" in csp
    assert "myqcloud.com" not in csp
    assert "connect-src 'self' ws: wss: blob: https://open.weixin.qq.com" in csp


@pytest.mark.asyncio
async def test_production_csp_allows_exact_cos_hosts_when_showcase_cos_on() -> None:
    """Showcase COS browser PUT requires bucket virtual-host in connect-src/media-src."""
    request = MagicMock()
    request.url.scheme = "https"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}
    cos_hosts = (
        "https://mindgraph-1400000000.cos.ap-beijing.myqcloud.com "
        "https://mindgraph-1400000000.cos.ap-beijing.tencentcos.cn"
    )

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=True):
                with patch.object(
                    middleware_module,
                    "cos_browser_csp_sources",
                    return_value=cos_hosts,
                ):
                    with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                        result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert f"connect-src 'self' ws: wss: blob: {cos_hosts} " in csp
    assert "https://open.weixin.qq.com" in csp
    assert f"media-src 'self' blob: {cos_hosts};" in csp


@pytest.mark.asyncio
async def test_production_csp_falls_back_to_unsafe_inline_without_nonce() -> None:
    """Non-SPA responses (no nonce on request.state) keep the permissive fallback."""
    request = MagicMock()
    request.url.scheme = "https"
    request.state = SimpleNamespace()
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "script-src 'self' 'unsafe-inline'" in csp
    assert "img-src 'self' data: https: blob:;" in csp
    assert "worker-src 'self'" in csp
    assert "nonce-" not in csp


def test_production_guard_rejects_partial_yannan_oauth(monkeypatch: pytest.MonkeyPatch) -> None:
    """A half-filled 雁南 OAuth registration must not start in production."""
    monkeypatch.setenv("YANNAN_OAUTH_CLIENT_ID", "mg-yannan")
    monkeypatch.delenv("YANNAN_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("YANNAN_OAUTH_AUTHORIZE_URL", raising=False)
    monkeypatch.delenv("YANNAN_OAUTH_TOKEN_URL", raising=False)
    monkeypatch.delenv("YANNAN_OAUTH_USERINFO_URL", raising=False)
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict("os.environ", {"CAPTCHA_PROVIDER": "legacy"}, clear=False):
                    with pytest.raises(RuntimeError, match="YANNAN_OAUTH_CLIENT_ID"):
                        guard.enforce_production_security_guards()


def test_production_guard_accepts_vendor_bayi_decryption_key() -> None:
    """Startup must accept the decryption key issued by 小致."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.object(
                    guard,
                    "BAYI_DECRYPTION_KEY",
                    "unit-test-bayi-vendor-key",
                ):
                    with patch.dict("os.environ", {"CAPTCHA_PROVIDER": "legacy"}, clear=False):
                        guard.enforce_production_security_guards()


def test_production_guard_allows_default_db_password() -> None:
    """Startup guard must not block the well-known dev DB password when DATABASE_URL is set."""
    guard = production_secrets_guard_module
    default_url = "postgresql://mindgraph_user:mindgraph_password@localhost:5432/mindgraph"
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_redis_url", return_value=None):
            with patch.dict(
                "os.environ",
                {
                    "DATABASE_URL": default_url,
                    "CAPTCHA_PROVIDER": "legacy",
                    "FEATURE_WORKSHOP_CHAT": "False",
                },
                clear=False,
            ):
                guard.enforce_production_security_guards()


def test_production_guard_warns_on_removed_oauth_master_flag(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Leftover FEATURE_OAUTH_LOGIN must not silently look like it still works."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict(
                    "os.environ",
                    {
                        "FEATURE_OAUTH_LOGIN": "True",
                        "FEATURE_WECHAT_LOGIN": "False",
                        "FEATURE_DINGTALK_LOGIN": "False",
                        "CAPTCHA_PROVIDER": "legacy",
                        "FEATURE_SMART_RESPONSE": "False",
                        "FEATURE_WORKSHOP_CHAT": "False",
                    },
                    clear=False,
                ):
                    with caplog.at_level(logging.WARNING, logger=guard.logger.name):
                        guard.enforce_production_security_guards()
    assert "FEATURE_OAUTH_LOGIN is removed" in caplog.text
    assert "FEATURE_WECHAT_LOGIN" in caplog.text


def test_production_guard_allows_oauth_without_wechat_secrets() -> None:
    """DingTalk OAuth can stay on while WeChat remains off and unconfigured."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict(
                    "os.environ",
                    {
                        "FEATURE_DINGTALK_LOGIN": "True",
                        "FEATURE_WECHAT_LOGIN": "False",
                        "WECHAT_OAUTH_APP_ID": "",
                        "WECHAT_OAUTH_APP_SECRET": "",
                        "EXTERNAL_BASE_URL": "https://example.com",
                        "CAPTCHA_PROVIDER": "legacy",
                        "FEATURE_SMART_RESPONSE": "False",
                        "FEATURE_WORKSHOP_CHAT": "False",
                    },
                    clear=False,
                ):
                    guard.enforce_production_security_guards()


def test_production_guard_ignores_partial_wechat_secrets_when_wechat_off() -> None:
    """Leftover WeChat secrets on local/dev do not abort when the flag is off."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict(
                    "os.environ",
                    {
                        "FEATURE_DINGTALK_LOGIN": "True",
                        "FEATURE_WECHAT_LOGIN": "False",
                        "WECHAT_OAUTH_APP_ID": "wx-test-app-id",
                        "WECHAT_OAUTH_APP_SECRET": "",
                        "CAPTCHA_PROVIDER": "legacy",
                        "FEATURE_SMART_RESPONSE": "False",
                        "FEATURE_WORKSHOP_CHAT": "False",
                    },
                    clear=False,
                ):
                    guard.enforce_production_security_guards()


def test_production_guard_rejects_partial_wechat_secrets() -> None:
    """AppID without Secret (or the reverse) is a production misconfig."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict(
                    "os.environ",
                    {
                        "FEATURE_DINGTALK_LOGIN": "True",
                        "FEATURE_WECHAT_LOGIN": "True",
                        "WECHAT_OAUTH_APP_ID": "wx-test-app-id",
                        "WECHAT_OAUTH_APP_SECRET": "",
                        "CAPTCHA_PROVIDER": "legacy",
                        "FEATURE_SMART_RESPONSE": "False",
                    },
                    clear=False,
                ):
                    with pytest.raises(RuntimeError, match="WECHAT_OAUTH"):
                        guard.enforce_production_security_guards()


def test_production_guard_rejects_unauthenticated_redis_when_required() -> None:
    """REQUIRE_REDIS_AUTH=true must block an unauthenticated REDIS_URL in production."""
    guard = production_secrets_guard_module
    safe_db = "postgresql://app:Str0ng-Secret@db.internal:5432/mindgraph"
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.dict(
            "os.environ",
            {
                "DATABASE_URL": safe_db,
                "REDIS_URL": "redis://localhost:6379/0",
                "REQUIRE_REDIS_AUTH": "true",
                "CAPTCHA_PROVIDER": "legacy",
            },
        ):
            with pytest.raises(RuntimeError, match="REDIS_URL"):
                guard.enforce_production_security_guards()


def test_production_guard_requires_fanout_secret_when_workshop_chat_on() -> None:
    """研习社 + Redis fan-out must stamp envelopes in production."""
    guard = production_secrets_guard_module
    with patch.object(guard, "_require_non_debug", return_value=True):
        with patch.object(guard, "_guard_database_url", return_value=None):
            with patch.object(guard, "_guard_redis_url", return_value=None):
                with patch.dict(
                    "os.environ",
                    {
                        "FEATURE_WORKSHOP_CHAT": "True",
                        "WS_REDIS_FANOUT_ENABLED": "true",
                        "COLLAB_FANOUT_ORIGIN_SECRET": "",
                        "CAPTCHA_PROVIDER": "legacy",
                        "FEATURE_SMART_RESPONSE": "False",
                    },
                    clear=False,
                ):
                    with pytest.raises(RuntimeError, match="COLLAB_FANOUT_ORIGIN_SECRET"):
                        guard.enforce_production_security_guards()


def test_allows_same_origin_showcase_frame_for_teaching_attachments() -> None:
    """Teaching design PDFs/Docs under showcase asset URLs may be same-origin iframed."""
    assert middleware_module.allows_same_origin_showcase_frame("/api/showcase/assets/case_square/abc_doc.pdf")
    assert middleware_module.allows_same_origin_showcase_frame("/api/showcase/assets/case_square/abc_doc.docx")
    assert middleware_module.allows_same_origin_showcase_frame("/static/case_square/abc_doc.pdf")
    assert not middleware_module.allows_same_origin_showcase_frame("/api/showcase/assets/case_square/abc.json")
    assert not middleware_module.allows_same_origin_showcase_frame("/static/announcement_images/thumb.png")


def test_showcase_publish_body_size_limit_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    """Local mode allows large multipart; COS mode shrinks to default API limit."""
    limit = middleware_module.SHOWCASE_MAX_BODY_SIZE
    default = middleware_module.MAX_REQUEST_BODY_SIZE
    resolver = middleware_module.max_request_body_size_for_path
    monkeypatch.setattr(middleware_module, "cos_showcase_enabled", lambda: False)
    assert resolver("/api/showcase/posts") == limit
    assert resolver("/api/showcase/posts/abc-123") == limit
    assert resolver("/api/auth/admin/showcase/posts/proxy") == limit
    assert resolver("/api/showcase/favorites") == default
    monkeypatch.setattr(middleware_module, "cos_showcase_enabled", lambda: True)
    assert resolver("/api/showcase/posts") == default
    assert resolver("/api/showcase/posts/abc/uploads/init") == default
    assert resolver("/api/auth/admin/showcase/posts/proxy") == default


def test_video_lesson_body_size_limit_path() -> None:
    """Lesson audio may exceed the default 5MB API body cap."""
    resolver = middleware_module.max_request_body_size_for_path
    assert resolver("/api/extension/video_teaching_design") == (middleware_module.VIDEO_LESSON_MAX_BODY_SIZE)
    assert resolver("/api/extension/video_teaching_design") > middleware_module.MAX_REQUEST_BODY_SIZE
    assert resolver("/api/extension/video_teaching_design/job-id") == (middleware_module.MAX_REQUEST_BODY_SIZE)


def test_worksheet_docx_body_size_limit_path() -> None:
    """Learning-sheet DOCX uploads may exceed the default 5MB API body cap."""
    resolver = middleware_module.max_request_body_size_for_path
    assert resolver("/api/export_worksheet_docx") == (middleware_module.WORKSHEET_DOCX_MAX_BODY_SIZE)
    assert resolver("/api/export_worksheet_docx") > middleware_module.MAX_REQUEST_BODY_SIZE
    assert resolver("/api/activity/diagram_export") == middleware_module.MAX_REQUEST_BODY_SIZE


def test_doc_summary_upload_body_size_limit_paths() -> None:
    """Document Summary / KS package uploads may exceed the default 5MB API body cap."""
    resolver = middleware_module.max_request_body_size_for_path
    limit = middleware_module.DOC_SUMMARY_UPLOAD_MAX_BODY_SIZE
    knowledge_limit = middleware_module.KNOWLEDGE_UPLOAD_MAX_BODY_SIZE
    assert resolver("/api/doc-summary/packages/12/documents/upload") == limit
    assert resolver("/api/knowledge-space/packages/12/documents/upload") == knowledge_limit
    assert limit > middleware_module.MAX_REQUEST_BODY_SIZE
    assert knowledge_limit > limit
    assert resolver("/api/doc-summary/packages/12/documents/ingest-text") == (middleware_module.MAX_REQUEST_BODY_SIZE)


@pytest.mark.asyncio
async def test_production_csp_allows_exact_cos_hosts_when_training_cos_on() -> None:
    """Course Builder COS browser PUT requires the same bucket hosts as Showcase."""
    request = MagicMock()
    request.url.scheme = "https"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}
    cos_hosts = (
        "https://mindgraph-1400000000.cos.ap-beijing.myqcloud.com "
        "https://mindgraph-1400000000.cos.ap-beijing.tencentcos.cn"
    )

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            with patch.object(middleware_module, "cos_showcase_enabled", return_value=False):
                with patch.object(middleware_module, "cos_training_enabled", return_value=True):
                    with patch.object(
                        middleware_module,
                        "cos_browser_csp_sources",
                        return_value=cos_hosts,
                    ):
                        with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                            result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert f"connect-src 'self' ws: wss: blob: {cos_hosts} " in csp
    assert f"media-src 'self' blob: {cos_hosts};" in csp


@pytest.mark.asyncio
async def test_production_csp_allows_exact_cos_hosts_when_auth_login_cos_on() -> None:
    """/auth login-hero 302 needs the same bucket hosts in media-src."""
    request = MagicMock()
    request.url.scheme = "https"
    request.state = SimpleNamespace(csp_nonce="testnonce123")
    response = MagicMock()
    response.headers = {}
    cos_hosts = (
        "https://mindgraph-1400000000.cos.ap-beijing.myqcloud.com "
        "https://mindgraph-1400000000.cos.ap-beijing.tencentcos.cn"
    )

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
                        return_value=True,
                    ):
                        with patch.object(
                            middleware_module,
                            "cos_browser_csp_sources",
                            return_value=cos_hosts,
                        ):
                            with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                                result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert f"connect-src 'self' ws: wss: blob: {cos_hosts} " in csp
    assert f"media-src 'self' blob: {cos_hosts};" in csp


def test_training_asset_complete_body_size_limit_path() -> None:
    """Course Builder complete uploads may exceed the default 5MB API body cap."""
    resolver = middleware_module.max_request_body_size_for_path
    limit = middleware_module.TRAINING_ASSET_MAX_BODY_SIZE
    assert resolver("/api/training/assets/complete") == limit
    assert limit > middleware_module.MAX_REQUEST_BODY_SIZE
    assert resolver("/api/training/assets/init") == middleware_module.MAX_REQUEST_BODY_SIZE


def test_dify_files_upload_body_size_limit_path() -> None:
    """MindMate Dify uploads may exceed the default 5MB API body cap."""
    resolver = middleware_module.max_request_body_size_for_path
    limit = middleware_module.DIFY_FILES_UPLOAD_MAX_BODY_SIZE
    assert resolver("/api/dify/files/upload") == limit
    assert limit > middleware_module.MAX_REQUEST_BODY_SIZE
    assert resolver("/api/dify/app/parameters") == middleware_module.MAX_REQUEST_BODY_SIZE


def test_seminar_background_upload_body_size_limit_path() -> None:
    """Seminar shared-folder uploads may be up to 20MB plus multipart overhead."""
    resolver = middleware_module.max_request_body_size_for_path
    limit = middleware_module.SEMINAR_BACKGROUND_UPLOAD_MAX_BODY_SIZE
    assert resolver("/api/mindmate/seminar/background-files") == limit
    assert limit > middleware_module.MAX_REQUEST_BODY_SIZE
    assert resolver("/api/mindmate/seminar/background-files/x/download") == (middleware_module.MAX_REQUEST_BODY_SIZE)


@pytest.mark.asyncio
async def test_block_showcase_static_uploads_returns_404() -> None:
    """Direct /static/case_square/ and /static/showcase/ access must be denied."""
    request = MagicMock()
    request.url.path = "/static/case_square/pending_doc.pdf"

    async def _call_next(_req):
        raise AssertionError("should not reach static mount")

    result = await middleware_module.block_showcase_static_uploads(request, _call_next)
    assert result.status_code == 404

    request.url.path = "/static/showcase/posts/x/thumbnail.png"
    result2 = await middleware_module.block_showcase_static_uploads(request, _call_next)
    assert result2.status_code == 404


@pytest.mark.asyncio
async def test_security_headers_allow_same_origin_frame_for_showcase_pdf() -> None:
    """Showcase PDF asset responses must not send X-Frame-Options: DENY."""
    request = MagicMock()
    request.url.scheme = "http"
    request.url.path = "/api/showcase/assets/case_square/post_doc.pdf"
    request.state = SimpleNamespace()
    response = MagicMock()
    response.headers = {}

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=False):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = True
            with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                result = await middleware_module.add_security_headers(request, _call_next)

    assert result.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "img-src 'self' data: http: https: blob:" in result.headers["Content-Security-Policy"]
    assert "frame-ancestors 'self'" in result.headers["Content-Security-Policy"]
    assert "frame-src 'self' blob: https://view.officeapps.live.com" in result.headers["Content-Security-Policy"]


@pytest.mark.asyncio
async def test_word_addin_csp_allows_office_js_cdn() -> None:
    """Hosted Word add-in shell must load Office.js from Microsoft CDN under prod CSP."""
    request = MagicMock()
    request.url.scheme = "https"
    request.url.path = "/word-addin/src/taskpane/mindgraph.html"
    request.state = SimpleNamespace()
    response = Response()
    response.headers["X-Frame-Options"] = "DENY"

    async def _call_next(_req):
        return response

    with patch.object(middleware_module, "is_https", return_value=True):
        with patch.object(middleware_module, "config") as mock_config:
            mock_config.debug = False
            with patch("services.auth.tsec.csp.tsec_csp_enabled", return_value=False):
                result = await middleware_module.add_security_headers(request, _call_next)

    csp = result.headers["Content-Security-Policy"]
    assert "https://appsforoffice.microsoft.com" in csp
    assert "script-src 'self' 'unsafe-inline' https://appsforoffice.microsoft.com" in csp
    assert "frame-src 'self' blob: https://365.kdocs.cn" in csp
    assert "frame-ancestors *" in csp
    assert "X-Frame-Options" not in result.headers
