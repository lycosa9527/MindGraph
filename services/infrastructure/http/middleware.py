"""
Middleware configuration for MindGraph application.

Handles:
- CORS configuration
- GZip compression
- Request body size limiting
- CSRF protection
- Security headers
- Cache control headers
- Request/response logging

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
import time
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Receive, Scope, Send

from config.settings import config
from services.admin.activity_record import record_admin_activity
from services.auth.bearer_token import has_authorization_mgat_bearer
from services.auth.security_logger import security_log
from services.auth.vpn_geo_enforcement import maybe_enforce_vpn_cn_geo_async
from services.infrastructure.http.course_resource_middleware import course_resource_host_gate
from services.infrastructure.http.db_restore_middleware import db_restore_gate_middleware
from services.infrastructure.http.feature_gate import feature_flag_gate
from services.infrastructure.http.sso_lock_middleware import school_sso_lock_middleware
from services.infrastructure.security.abuseipdb_middleware import abuseipdb_middleware
from services.infrastructure.utils.log_user_context import bind_log_user, reset_log_user
from services.infrastructure.utils.spa_handler import (
    apply_no_cache_headers,
    is_public_static_path,
    should_apply_api_no_cache,
    should_apply_no_cache,
)
from services.infrastructure.http.security_csp import (
    NON_DOCUMENT_CONTENT_SECURITY_POLICY,
    debug_content_security_policy,
    production_content_security_policy,
    response_uses_short_csp,
    word_addin_content_security_policy,
)
from services.features.training.storage.backend import cos_training_enabled
from services.features.training_center.cdn_media import course_cdn_csp_source
from services.features.vod.browser_csp import (
    vod_browser_connect_sources,
    vod_browser_media_sources,
    vod_browser_script_sources,
)
from services.showcase.storage import cos_showcase_enabled
from services.library.course_resource_login_gate import course_handoff_content_security_policy
from services.library.course_resource_serve import course_site_content_security_policy
from services.utils.tencent_cos_client import (
    cos_browser_csp_sources,
    cos_credentials_configured,
)
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR, resolve_authenticated_user_optional
from utils.auth.course_resource_host import (
    course_resource_hostname,
    course_resource_origin,
    is_course_resource_host_header,
)
from utils.auth.mg_client import REQUEST_STATE_MG_CLIENT
from utils.auth.org_sso_lock import is_org_sso_locked_http_exception
from utils.auth.request_helpers import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    get_client_ip,
    set_csrf_cookie,
)
from utils.auth.request_helpers import (
    is_https as request_is_https,
)
from utils.auth.school_public_host import school_cors_origin_regex, school_trusted_host_pattern
from utils.db.rls_context import RlsContext, reset_rls_context, set_rls_context

logger = logging.getLogger(__name__)

# Maximum request body size (5MB) - prevents DoS attacks via large payloads
MAX_REQUEST_BODY_SIZE = 5 * 1024 * 1024  # 5MB
# Extension lesson audio: 128MB soundtrack plus multipart fields
VIDEO_LESSON_MAX_BODY_SIZE = 132 * 1024 * 1024
# Showcase publish: doc + optional videos (see showcase_helpers VIDEO_MAX_BYTES)
SHOWCASE_MAX_BODY_SIZE = 105 * 1024 * 1024  # 100MB + multipart overhead
# Learning-sheet DOCX: up to 20MB diagram PNG + multipart meta overhead
WORKSHEET_DOCX_MAX_BODY_SIZE = 22 * 1024 * 1024
# Document Summary file upload: 20MB file + multipart overhead
DOC_SUMMARY_UPLOAD_MAX_BODY_SIZE = 22 * 1024 * 1024
# Personal knowledge file upload: 50MB file + multipart overhead
KNOWLEDGE_UPLOAD_MAX_BODY_SIZE = 52 * 1024 * 1024
# Course Builder assets: video/media 100MB + multipart overhead (bytes go API → COS)
TRAINING_ASSET_MAX_BODY_SIZE = 105 * 1024 * 1024
# MindMate / Dify chat upload: Dify video cap 100MB + multipart overhead
DIFY_FILES_UPLOAD_MAX_BODY_SIZE = 105 * 1024 * 1024
DIFY_FILES_UPLOAD_PATH = "/api/dify/files/upload"
# Seminar shared folder: 20MB file + multipart overhead (see MAX_BACKGROUND_BYTES)
SEMINAR_BACKGROUND_UPLOAD_MAX_BODY_SIZE = 22 * 1024 * 1024
SEMINAR_BACKGROUND_UPLOAD_PATH = "/api/mindmate/seminar/background-files"
# WorkBuddy course zip: 50MB file + multipart overhead
COURSE_RESOURCE_UPLOAD_MAX_BODY_SIZE = 52 * 1024 * 1024


def _is_document_upload_path(path: str) -> bool:
    """True for Document Summary package uploads. Personal knowledge has its own cap."""
    return path.endswith("/documents/upload") and path.startswith("/api/doc-summary/packages/")


def cos_auth_login_csp_enabled() -> bool:
    """True when /auth may 302 the browser to a COS login hero."""
    return bool(config.COS_AUTH_LOGIN_ENABLED) and cos_credentials_configured()


def _clip_teaching_cos_enabled() -> bool:
    """True when clip playback and upload go straight to the shared COS folder."""
    return config.FEATURE_CLIP_TEACHING is True and cos_credentials_configured()


def _browser_cos_connect_enabled() -> bool:
    """True when the browser may PUT/GET private COS (Showcase, training, login, clips)."""
    return (
        cos_showcase_enabled() or cos_training_enabled() or cos_auth_login_csp_enabled() or _clip_teaching_cos_enabled()
    )


def _vod_feature_on() -> bool:
    """True only for a real on flag. A MagicMock config must not widen CSP."""
    return config.FEATURE_VOD is True or config.FEATURE_CLIP_TEACHING is True


def _page_is_plain_http(request: Request) -> bool:
    """True only when the browser page itself is http.

    TLS-terminating nginx keeps the ASGI scheme as ``http`` and sets
    ``X-Forwarded-Proto: https``. Those responses stay https-only.
    ``is_https`` covers that header; a MagicMock scheme still adds nothing.
    """
    scheme = request.url.scheme
    if not isinstance(scheme, str) or scheme != "http":
        return False
    return not is_https(request)


def _vod_connect_clause(request: Request) -> str:
    """connect-src origins for upload and TCPlayer when the online library is on."""
    if not _vod_feature_on():
        return ""
    license_url = str(getattr(config, "TENCENT_VOD_LICENSE_URL", "") or "")
    sources = vod_browser_connect_sources(
        license_url,
        include_plain_http=_page_is_plain_http(request),
    )
    if not sources:
        return ""
    return f" {sources}"


def _vod_script_clause() -> str:
    """script-src origin TCPlayer uses to load hls and crypto helpers."""
    if not _vod_feature_on():
        return ""
    sources = vod_browser_script_sources()
    if not sources:
        return ""
    return f" {sources}"


def _vod_media_clause() -> str:
    """media-src origin for the default VOD play domain."""
    if not _vod_feature_on():
        return ""
    sources = vod_browser_media_sources()
    if not sources:
        return ""
    return f" {sources}"


def max_request_body_size_for_path(path: str) -> int:
    """Per-route body limit; shrink Showcase when COS mode (no large multipart)."""
    if path == "/api/extension/video_teaching_design":
        return VIDEO_LESSON_MAX_BODY_SIZE
    if path == "/api/export_worksheet_docx":
        return WORKSHEET_DOCX_MAX_BODY_SIZE
    if path == "/api/training/assets/complete":
        return TRAINING_ASSET_MAX_BODY_SIZE
    if path.startswith("/api/clip-teaching/") and path.endswith("/video"):
        return TRAINING_ASSET_MAX_BODY_SIZE
    if path == DIFY_FILES_UPLOAD_PATH:
        return DIFY_FILES_UPLOAD_MAX_BODY_SIZE
    if path == SEMINAR_BACKGROUND_UPLOAD_PATH:
        return SEMINAR_BACKGROUND_UPLOAD_MAX_BODY_SIZE
    if path == "/api/my-library/course-resources" or (
        path.startswith("/api/my-library/course-resources/") and path.endswith("/replace")
    ):
        return COURSE_RESOURCE_UPLOAD_MAX_BODY_SIZE
    if path.startswith("/api/knowledge-space/packages/") and path.endswith("/documents/upload"):
        return KNOWLEDGE_UPLOAD_MAX_BODY_SIZE
    if _is_document_upload_path(path):
        return DOC_SUMMARY_UPLOAD_MAX_BODY_SIZE
    showcase_paths = (
        path == "/api/showcase/posts"
        or path.startswith("/api/showcase/posts/")
        or path == "/api/showcase/admin/posts/proxy"
    )
    if showcase_paths:
        if cos_showcase_enabled():
            # Metadata + init/complete JSON only — large bytes go browser→COS
            return MAX_REQUEST_BODY_SIZE
        return SHOWCASE_MAX_BODY_SIZE
    return MAX_REQUEST_BODY_SIZE


def is_https(request: Request) -> bool:
    """Check if request is over HTTPS (shared with auth cookie helpers)."""
    return request_is_https(request)


_EMBEDDABLE_SHOWCASE_SUFFIXES = (".pdf", ".doc", ".docx")
_STREAMING_STATIC_SUFFIXES = (".mp4", ".webm", ".mov", ".m4v", ".m4a")


def _is_library_file(path: str) -> bool:
    """Library files need byte ranges both before and after compression middleware."""
    return (path.startswith("/api/library/documents/") and "/file" in path) or (
        path.startswith("/api/my-library/learning-sheets/") and path.endswith("/file")
    )


def gzip_skips_path(path: str) -> bool:
    """True when gzip would break range-friendly PDF or media bodies."""
    lower = path.lower()
    if lower.endswith(_STREAMING_STATIC_SUFFIXES) or lower.endswith(".pdf"):
        return True
    if _is_library_file(path):
        return True
    return "/background-files/" in lower and lower.endswith("/preview")


def allows_same_origin_showcase_frame(path: str) -> bool:
    """Showcase teaching attachments may be previewed in same-origin iframes."""
    # Public static mount is blocked; assets are served via authenticated API.
    if path.startswith("/api/showcase/assets/"):
        lower = path.lower()
        return lower.endswith(_EMBEDDABLE_SHOWCASE_SUFFIXES)
    if not (path.startswith("/static/case_square/") or path.startswith("/static/showcase/")):
        return False
    lower = path.lower()
    return lower.endswith(_EMBEDDABLE_SHOWCASE_SUFFIXES)


async def block_chat_static_uploads(request: Request, call_next):
    """
    Block direct HTTP access to workshop chat uploads on disk.

    Chat attachments must be fetched via authenticated
    ``/api/workshop-chat/attachments/{id}/download`` instead of world-readable
    ``/static/chat/`` URLs.
    """
    if request.url.path.startswith("/static/chat/"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return await call_next(request)


async def block_showcase_static_uploads(request: Request, call_next):
    """
    Block direct HTTP access to Showcase files on disk.

    Pending and approved assets must be fetched via authenticated
    ``/api/showcase/assets/...`` so non-approved posts are not world-readable.
    """
    static_path = request.url.path
    if static_path.startswith("/static/case_square/") or static_path.startswith("/static/showcase/"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return await call_next(request)


async def limit_request_body_size(request: Request, call_next):
    """
    Limit request body size to prevent DoS attacks.

    Rejects requests with Content-Length exceeding MAX_REQUEST_BODY_SIZE.
    This protects against attackers trying to exhaust server memory/disk
    by sending extremely large payloads (e.g., 100MB diagram specs).

    Note: This checks Content-Length header, which can be spoofed.
    For complete protection, also limit at reverse proxy level (Nginx).
    """
    content_length = request.headers.get("content-length")
    max_size = max_request_body_size_for_path(request.url.path)
    if content_length:
        try:
            size = int(content_length)
            if size > max_size:
                client_ip = request.client.host if request.client else "unknown"
                security_log.input_validation_failed(
                    field="request_body",
                    reason=(f"size {size / 1024 / 1024:.1f}MB exceeds {max_size / 1024 / 1024:.0f}MB limit"),
                    ip=client_ip,
                    value_size=size,
                )
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body too large. Maximum size is {max_size // 1024 // 1024}MB"},
                )
        except ValueError:
            # Invalid Content-Length header, let it pass (will fail elsewhere if malformed)
            pass

    return await call_next(request)


def _host_name(netloc: str) -> str:
    """Hostname without the port. Bracketed IPv6 keeps the address inside the brackets."""
    if netloc.startswith("["):
        end = netloc.find("]")
        return netloc[1:end].lower() if end > 1 else ""
    return netloc.split(":", 1)[0].lower()


def _loopback_pair(origin_host: str, request_host: str) -> bool:
    """True when both sides are this machine. The dev server uses another localhost port."""
    loopback = {"localhost", "127.0.0.1", "::1"}
    return _host_name(origin_host) in loopback and _host_name(request_host) in loopback


def _expected_cross_origin(origin: str, origin_host: str, request_host: str) -> bool:
    """True for local Vite ports and Chrome/Edge extension callers."""
    if _loopback_pair(origin_host, request_host):
        return True
    return urlparse(origin).scheme == "chrome-extension"


async def csrf_protection(request: Request, call_next):
    """
    CSRF protection middleware for state-changing operations.

    Validates:
    - Origin header for POST/PUT/DELETE/PATCH requests
    - CSRF token for authenticated requests (if token provided)

    Uses SameSite cookies (already set) + Origin validation for defense in depth.
    """
    # Only check state-changing methods
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        # Skip CSRF check for:
        # - Public endpoints (login, register, etc.)
        # - API endpoints that use API keys (different auth mechanism)
        # - Health checks
        skip_paths = [
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/tsec/exchange",
            "/api/frontend_log",
            "/api/mindbot",
            "/api/mcp",
            "/health",
            "/health/",
            "/docs",
            "/redoc",
            "/openapi.json",
        ]

        if any(request.url.path.startswith(path) for path in skip_paths):
            return await call_next(request)
        course_enter = (
            is_course_resource_host_header(request.headers.get("host") or "") and request.url.path == "/enter"
        )
        if course_enter:
            return await call_next(request)

        # Validate Origin header for cross-origin requests
        origin = request.headers.get("Origin")
        _referer = request.headers.get("Referer")  # Available for future use

        if origin:
            # Extract host from origin
            try:
                origin_host = urlparse(origin).netloc
                request_host = request.url.netloc

                # Allow same-origin requests
                if origin_host == request_host:
                    pass  # Same origin, allow
                else:
                    # Cross-origin: logged only — intentional SameSite-cookie CSRF tradeoff.
                    # Tighten with Origin allowlist or mandatory X-CSRF-Token if policy changes.
                    # Vite localhost ports and chrome-extension:// callers are expected.
                    log = logger.debug if _expected_cross_origin(origin, origin_host, request_host) else logger.warning
                    log(
                        "Cross-origin request detected: Origin=%s, Host=%s",
                        origin_host,
                        request_host,
                    )
                    # Don't block - SameSite cookies will prevent CSRF
            except (ValueError, AttributeError) as e:
                logger.debug("Origin validation error (non-critical): %s", e)

        # mgat_ clients (OpenClaw, Chrome extension, file-reader) authenticate via
        # Authorization header; browsers may still attach session cookies from a
        # prior web login — skip double-submit CSRF only for explicit mgat_ Bearer.
        if not has_authorization_mgat_bearer(request):
            # Require double-submit CSRF token for cookie-authenticated mutations.
            # Migration-safe: when the access_token cookie exists but no csrf_token
            # cookie has been issued yet (e.g. sessions created before this rollout),
            # allow the request once and let the response below bootstrap the cookie.
            # Strict match is enforced as soon as the csrf_token cookie is present.
            csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
            if request.cookies.get("access_token"):
                if csrf_cookie:
                    csrf_header = request.headers.get(CSRF_HEADER_NAME)
                    if not csrf_header or csrf_header != csrf_cookie:
                        logger.warning("CSRF token missing or invalid for %s", request.url.path)
                        return JSONResponse(
                            status_code=403,
                            content={"detail": "Invalid or missing CSRF token"},
                        )
                else:
                    logger.info("CSRF bootstrap: issuing csrf_token cookie for %s", request.url.path)
                    security_log.csrf_bootstrap(request.url.path, ip=get_client_ip(request))
            elif request.headers.get(CSRF_HEADER_NAME):
                csrf_header = request.headers.get(CSRF_HEADER_NAME)
                if csrf_cookie and csrf_header != csrf_cookie:
                    logger.warning("CSRF token mismatch for %s", request.url.path)
                    return JSONResponse(status_code=403, content={"detail": "Invalid CSRF token"})

    response = await call_next(request)

    # Bootstrap the double-submit cookie for authenticated users that don't have
    # one yet (new logins are seeded in set_auth_cookies; this covers pre-existing
    # sessions and any safe-method request that arrives first).
    if request.cookies.get("access_token") and not request.cookies.get(CSRF_COOKIE_NAME):
        set_csrf_cookie(response, request)

    return response


async def add_security_headers(request: Request, call_next):
    """
    Add security headers to all HTTP responses.

    Protects against:
    - Clickjacking (X-Frame-Options)
    - MIME sniffing attacks (X-Content-Type-Options)
    - XSS attacks (X-XSS-Protection, Content-Security-Policy)
    - Information leakage (Referrer-Policy)

    CSP Policy Notes:
    - script-src: Vue SPA shell responses carry a per-request nonce (set by the SPA
      handler on request.state) so 'unsafe-inline' is dropped for the app shell.
      Legacy template responses without a nonce keep 'unsafe-inline' for their
      inline onclick handlers / config bootstrap.
    - /word-addin/*: allow Microsoft Office.js CDN (see ``word_addin_content_security_policy``).
    - OAuth QR: always allow official WxLogin.js (res.wx.qq.com) and the
      open.weixin.qq.com iframe, plus DingTalk ddlogin.js / login.dingtalk.com.
    - style-src: keeps 'unsafe-inline' — Vue/Element Plus inject styles at runtime
      via JS, which a nonce cannot cover. When T-Sec is live, also allow the
      TJCaptcha stylesheet CDNs (otherwise the widget times out blank).
    - worker-src: production stays 'self' unless T-Sec is live, then blob: so
      TJCaptcha can spawn its same-origin worker (Kitty Fun-ASR uses a static
      /public worker and does not need blob:).
    - ws:/wss:: Required for Kitty Agent WebSocket connections
    - data: URIs: Required for canvas-to-image conversions
    - connect-src / media-src: when Showcase, training, or /auth login-hero COS
      is on, allow the configured bucket virtual-host endpoints for
      browser→COS presigned PUT / media. When FEATURE_VOD or
      FEATURE_CLIP_TEACHING is on, connect-src allows upload and TCPlayer play
      hosts, script-src allows tcsdk.com, and media-src allows the default vod2
      play domain.
    - JSON and redirects are not documents. They carry a short
      ``default-src 'none'`` policy. HTML keeps the document policy. A
      cookie-bearing login JSON or OAuth/SSO 303 with the document policy does
      not fit nginx's default 4KB upstream header buffer.
    - DEBUG mode: Allows Swagger UI CDN (cdn.jsdelivr.net) for /docs endpoint

    Reviewed: 2025-10-26 - All directives verified against actual codebase
    """
    response = await call_next(request)

    path = request.url.path
    is_word_addin = isinstance(path, str) and path.startswith("/word-addin/")
    same_origin_frame = allows_same_origin_showcase_frame(path)

    # Prevent clickjacking (stops site being embedded in iframes).
    # Office Word hosts the add-in shell in a runtime frame/WebView — do not DENY.
    if is_word_addin:
        # Starlette MutableHeaders has no pop(); Office hosts the task pane in a frame.
        if "X-Frame-Options" in response.headers:
            del response.headers["X-Frame-Options"]
    else:
        response.headers["X-Frame-Options"] = "SAMEORIGIN" if same_origin_frame else "DENY"

    # Prevent MIME sniffing (stops browser from guessing content types)
    response.headers["X-Content-Type-Options"] = "nosniff"

    # Note: X-XSS-Protection is intentionally omitted. The header is deprecated,
    # ignored by modern browsers, and can introduce vulnerabilities in legacy
    # ones; CSP (below) is the correct XSS control.

    # Content Security Policy (controls what resources can load)
    # Tailored specifically for MindGraph's architecture
    # In DEBUG mode, allow Swagger UI CDN for /docs and /redoc endpoints
    status_code = response.status_code if isinstance(response.status_code, int) else None
    if response_uses_short_csp(
        content_type=response.headers.get("content-type"),
        status_code=status_code,
    ):
        response.headers["Content-Security-Policy"] = NON_DOCUMENT_CONTENT_SECURITY_POLICY
    else:
        frame_ancestors = "'self'" if same_origin_frame else "'none'"
        # Direct browser PUT to private COS (Showcase / Course Builder). Omit when
        # COS is off so connect-src stays least-privilege. Online-library uploads
        # add VOD upload, play, and tcsdk.com hosts only when FEATURE_VOD or
        # FEATURE_CLIP_TEACHING is on.
        # SPA serve strips Vite CSP <meta> so this header is the sole document policy.
        cos_connect = cos_browser_csp_sources() if _browser_cos_connect_enabled() else ""
        cos_connect_clause = f" {cos_connect}" if cos_connect else ""
        course_cdn_clause = course_cdn_csp_source()
        vod_connect_clause = _vod_connect_clause(request) + course_cdn_clause
        vod_script_clause = _vod_script_clause()
        vod_media_clause = _vod_media_clause()
        media_src = f"media-src 'self' blob:{cos_connect_clause}{vod_media_clause}{course_cdn_clause}; "
        if is_course_resource_host_header(request.headers.get("host") or ""):
            response.headers["Content-Security-Policy"] = course_site_content_security_policy()
        elif isinstance(path, str) and path.startswith("/c/"):
            origin = course_resource_origin(https=request_is_https(request), port=request.url.port)
            response.headers["Content-Security-Policy"] = course_handoff_content_security_policy(origin)
        elif is_word_addin:
            response.headers["Content-Security-Policy"] = word_addin_content_security_policy()
        elif config.debug:
            response.headers["Content-Security-Policy"] = debug_content_security_policy(
                frame_ancestors,
                cos_connect_clause,
                media_src,
                vod_connect_clause,
                vod_script_clause,
            )
        else:
            response.headers["Content-Security-Policy"] = production_content_security_policy(
                getattr(request.state, "csp_nonce", None),
                frame_ancestors,
                cos_connect_clause,
                media_src,
                vod_connect_clause,
                vod_script_clause,
            )

    # Referrer Policy (controls info sent in Referer header)
    # Course-host pages keep no-referrer so uploaded HTML cannot leak /{token}/.
    # App-host /c/ uses the site default: no-referrer would turn the handoff
    # form POST Origin into "null", and POST /enter would reject the ticket.
    # OAuth, embed, and school SSO handlers set no-referrer on the redirect
    # the browser follows; keep that value when the handler already chose one.
    if "Referrer-Policy" not in response.headers:
        if is_course_resource_host_header(request.headers.get("host") or ""):
            response.headers["Referrer-Policy"] = "no-referrer"
        else:
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    # Permissions Policy (restrict access to browser features)
    # Only allow microphone (for Kitty Agent), disable everything else.
    # Uploaded course pages must not prompt for the microphone.
    if is_course_resource_host_header(request.headers.get("host") or "") or (
        isinstance(path, str) and path.startswith("/c/")
    ):
        response.headers["Permissions-Policy"] = "microphone=(), camera=(), geolocation=(), payment=()"
    else:
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(), payment=()"

    if is_https(request):
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"

    return response


async def add_cache_control_headers(request: Request, call_next):
    """
    Add cache control headers for static files.

    Strategy:
    - /assets/* (content-hashed Vue bundles): cache 1 year, immutable
    - /pdfjs/* (unhashed pdf.js CMaps, fonts, WASM): cache 1 hour
    - SPA shell routes, HTML, PWA bootstrap (sw.js, manifest): no-store
    - /api/* without explicit Cache-Control: no-store (SSE/image routes set their own)

    SPA path detection uses ``is_spa_route()`` in spa_handler (aligned with vue_spa
    catch-all) so new client routes do not require a manual no-cache list.
    """
    response = await call_next(request)

    path = request.url.path
    content_type = response.headers.get("content-type")

    if path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.startswith("/pdfjs/"):
        # Unhashed CMaps and WASM. Reused across previews, refreshed after a deploy.
        response.headers["Cache-Control"] = "public, max-age=3600"
    elif (
        should_apply_no_cache(path, content_type)
        or should_apply_api_no_cache(path, response)
        or path.startswith("/static/case_square/")
        and path.lower().endswith(".pdf")
        or path.startswith("/api/showcase/assets/")
        and path.lower().endswith(".pdf")
    ):
        apply_no_cache_headers(response)

    return response


async def enforce_streaming_body_limit(request: Request, call_next):
    """
    Enforce body size when Content-Length is absent (chunked uploads).

    Complements ``limit_request_body_size`` which only inspects Content-Length.
    Multipart is included so omitting Content-Length cannot bypass the cap.
    """
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        content_length = request.headers.get("content-length")
        max_size = max_request_body_size_for_path(request.url.path)
        if not content_length:
            try:
                body = await request.body()
            except ClientDisconnect:
                logger.debug(
                    "Client disconnected while reading streamed body: %s",
                    request.url.path,
                )
                return Response(status_code=204)
            if len(body) > max_size:
                client_ip = get_client_ip(request)
                security_log.input_validation_failed(
                    field="request_body",
                    reason=(
                        f"streamed size {len(body) / 1024 / 1024:.1f}MB exceeds {max_size / 1024 / 1024:.0f}MB limit"
                    ),
                    ip=client_ip,
                    value_size=len(body),
                )
                return JSONResponse(
                    status_code=413,
                    content={"detail": (f"Request body too large. Maximum size is {max_size // 1024 // 1024}MB")},
                )
    return await call_next(request)


class SelectiveGZipMiddleware:
    """
    GZip middleware that excludes PDF files from compression.

    PDF files must not be compressed because:
    1. They are already compressed internally
    2. Compression breaks HTTP range requests needed for lazy loading
    3. Range requests require byte-level accuracy which is lost with compression
    """

    def __init__(
        self,
        app: ASGIApp,
        minimum_size: int = 1000,
        compresslevel: int = 9,
    ):
        """Wrap Starlette GZipMiddleware; skip compression for range-sensitive paths."""
        self.app = app
        # Use the public GZipMiddleware API (not GZipResponder). Newer Starlette
        # requires thread_minimum_size on GZipResponder; GZipMiddleware supplies
        # the default and stays compatible with older FastAPI-pinned releases.
        self._gzip = GZipMiddleware(
            app,
            minimum_size=minimum_size,
            compresslevel=compresslevel,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Bypass gzip for PDF/media; otherwise delegate to GZipMiddleware."""
        if scope["type"] == "http" and gzip_skips_path(str(scope.get("path", ""))):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http":
            await self._gzip(scope, receive, send)
            return
        await self.app(scope, receive, send)


async def ensure_pdf_range_support(request: Request, call_next):
    """
    Ensure PDF responses have proper headers for range request support.

    This runs after the response is created to add Accept-Ranges header
    if it's missing. This is a safety net in case SelectiveGZipMiddleware
    doesn't catch all cases.
    """
    response = await call_next(request)

    # Check if this is a PDF file response
    content_type = response.headers.get("Content-Type", "")
    path = request.url.path

    if content_type == "application/pdf" or _is_library_file(path):
        # Ensure Accept-Ranges is set for range request support
        if "Accept-Ranges" not in response.headers:
            response.headers["Accept-Ranges"] = "bytes"
        # Ensure Content-Encoding is not set (shouldn't be, but double-check)
        if "Content-Encoding" in response.headers:
            encoding = response.headers["Content-Encoding"]
            if encoding in ("gzip", "deflate", "br"):
                logger.warning(
                    "[Middleware] PDF file was compressed (%s), removing compression header. "
                    "This breaks range requests! Path: %s",
                    encoding,
                    path,
                )
                del response.headers["Content-Encoding"]

    return response


async def auth_context_middleware(request: Request, call_next):
    """
    Resolve JWT/mgat_ User once per request so geo middleware and Depends() reuse it.

    Public static paths (``/assets/*``, ``/static/*``, PWA icons, etc.) skip session
    validation — browsers send auth cookies on same-origin asset requests, which would
    otherwise trigger hundreds of redundant Redis session checks on cold loads.
    """
    if request.method == "OPTIONS":
        return await call_next(request)
    if is_public_static_path(request.url.path):
        token = set_rls_context(RlsContext.deny_default())
        try:
            return await call_next(request)
        finally:
            reset_rls_context(token)
    try:
        user = await resolve_authenticated_user_optional(request)
    except HTTPException as exc:
        if is_org_sso_locked_http_exception(exc):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        raise
    log_user_token = None
    if user is not None:
        setattr(request.state, AUTH_CONTEXT_USER_ATTR, user)
        log_user_token = bind_log_user(user)
    preset = getattr(request.state, "rls_context", None)
    if preset is not None:
        token = set_rls_context(preset)
    elif user is not None:
        token = set_rls_context(RlsContext.from_user(user))
    else:
        token = set_rls_context(RlsContext.deny_default())
    try:
        response = await call_next(request)
        if user is not None:
            await record_admin_activity(request, response, user)
        return response
    finally:
        reset_log_user(log_user_token)
        reset_rls_context(token)


async def vpn_cn_geo_middleware(request: Request, call_next):
    """
    Block non-mainland-phone users when JWT country baseline (at login) was non-CN
    and the client later resolves to CN (VPN / travel), after Redis fast path.
    """
    if request.method == "OPTIONS":
        return await call_next(request)
    blocked = await maybe_enforce_vpn_cn_geo_async(request)
    if blocked is not None:
        return blocked
    return await call_next(request)


async def log_requests(request: Request, call_next):
    """Log HTTP requests/responses with timing. Does not read the request body."""
    start_time = time.time()

    # For Vue assets, include version info in log for debugging
    log_path = request.url.path
    if request.url.path.startswith("/assets/") and request.url.query:
        log_path = f"{request.url.path}?{request.url.query}"

    # Process request
    response = await call_next(request)

    # Log combined request/response to save space (skip noisy immutable asset traffic)
    response_time = time.time() - start_time
    if not is_public_static_path(request.url.path):
        mg_client = getattr(request.state, REQUEST_STATE_MG_CLIENT, None)
        if isinstance(mg_client, str) and mg_client:
            logger.debug(
                "Request: %s %s from %s client=%s Response: %s in %.3fs",
                request.method,
                log_path,
                get_client_ip(request),
                mg_client,
                response.status_code,
                response_time,
            )
        else:
            logger.debug(
                "Request: %s %s from %s Response: %s in %.3fs",
                request.method,
                log_path,
                get_client_ip(request),
                response.status_code,
                response_time,
            )

    # Monitor slow requests (thresholds based on endpoint type)
    if "generate_png" in request.url.path and response_time > 20:
        logger.warning(
            "Slow PNG generation: %s %s took %.3fs",
            request.method,
            request.url.path,
            response_time,
        )
    elif "generate_graph" in request.url.path and response_time > 8:
        # Unified threshold: initial gen is typically 2-8s; autocomplete streams
        # often run ~10-12s. Avoid body peek just to split the two cases.
        logger.warning(
            "Slow graph generation: %s %s took %.3fs",
            request.method,
            request.url.path,
            response_time,
        )
    elif "ai_brainstorm" in request.url.path and response_time > 10:
        # AI brainstorm streams from 4 LLMs, 5-8s is normal
        logger.warning(
            "Slow AI brainstorm: %s %s took %.3fs",
            request.method,
            request.url.path,
            response_time,
        )
    elif request.url.path.startswith("/api/thinking/") and response_time > 10:
        # LLM calls take 3-8s normally
        logger.warning(
            "Slow thinking mode: %s %s took %.3fs",
            request.method,
            request.url.path,
            response_time,
        )
    elif response_time > 5:
        # Other endpoints (static files, auth, etc.) should be fast
        logger.warning(
            "Slow request: %s %s took %.3fs",
            request.method,
            request.url.path,
            response_time,
        )

    return response


def _allowed_hosts() -> list[str]:
    """Host allowlist for ``TrustedHostMiddleware``.

    Reads ``ALLOWED_HOSTS`` (comma-separated). When unset, defaults to ``["*"]``
    (permissive) so existing dev/deployments are unaffected; set it in
    production to the public hostname(s) to mitigate Host-header injection and
    cache poisoning. ``localhost``/``127.0.0.1`` are always permitted for
    health checks and local probes.
    """
    raw = os.getenv("ALLOWED_HOSTS", "").strip()
    if not raw:
        return ["*"]
    hosts = [h.strip() for h in raw.split(",") if h.strip()]
    if not hosts:
        return ["*"]
    for local in ("localhost", "127.0.0.1", "course.localhost"):
        if local not in hosts:
            hosts.append(local)
    course_host = course_resource_hostname()
    if course_host and course_host not in hosts and "*" not in hosts:
        hosts.append(course_host)
    school_pattern = school_trusted_host_pattern()
    if school_pattern not in hosts and "*" not in hosts:
        hosts.append(school_pattern)
    return hosts


def setup_middleware(app: FastAPI):
    """
    Register all middleware with the FastAPI application.

    Order matters - middleware is executed in reverse order of registration.
    """
    # Host header validation (mitigates Host-header injection / cache poisoning).
    # Rejects requests whose Host is not in ALLOWED_HOSTS before they reach
    # route handlers. Permissive by default; enforced when ALLOWED_HOSTS is set.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts())

    # CORS Middleware
    # Extract server URL once to avoid linter warnings about constant access
    base_server_url = config.server_url
    if config.debug:
        # Development: Allow multiple origins
        allowed_origins = [
            base_server_url,
            "http://localhost:3000",
            "http://localhost:9527",
            "http://127.0.0.1:9527",
            "http://localhost:41732",
            "http://127.0.0.1:41732",
        ]
    else:
        # Production: Restrict to specific origins
        allowed_origins = [base_server_url]

    # Localhost any port: Office Word add-in (https) and local Vite/dev shells
    # calling deployed API hosts for embed handoff. Private LAN remains debug-only.
    localhost_origin_regex = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    lan_origin_regex = (
        r"^https?://(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?$"
    )
    school_origin_regex = school_cors_origin_regex()
    cors_origin_regex = (
        f"(?:{localhost_origin_regex})|(?:{lan_origin_regex})|(?:{school_origin_regex})"
        if config.debug
        else f"(?:{localhost_origin_regex})|(?:{school_origin_regex})"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_origin_regex=cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag", "X-MG-Diagram-Id", "X-MG-Save-Error", "Content-Disposition"],
    )

    # GZip Compression with PDF exclusion
    # Use custom SelectiveGZipMiddleware that excludes PDF files to support range requests
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=1000)

    # Custom middleware (registered as decorators, executed in order)
    # Note: Middleware executes in reverse order of registration
    # So log_requests runs first, then add_cache_control_headers, etc.
    app.middleware("http")(block_chat_static_uploads)
    app.middleware("http")(block_showcase_static_uploads)
    app.middleware("http")(enforce_streaming_body_limit)
    app.middleware("http")(limit_request_body_size)
    app.middleware("http")(abuseipdb_middleware)
    app.middleware("http")(course_resource_host_gate)
    app.middleware("http")(csrf_protection)
    app.middleware("http")(add_security_headers)
    app.middleware("http")(add_cache_control_headers)
    app.middleware("http")(ensure_pdf_range_support)  # Safety net for PDF headers
    app.middleware("http")(log_requests)
    app.middleware("http")(feature_flag_gate)
    # Register geo before auth_context: Starlette runs last-added middleware first, so
    # auth_context resolves User/RLS, then vpn_cn_geo reuses request.state (see docstring).
    app.middleware("http")(vpn_cn_geo_middleware)
    app.middleware("http")(school_sso_lock_middleware)
    app.middleware("http")(auth_context_middleware)
    # Last registered runs first: pause API/health before auth opens a DB session.
    app.middleware("http")(db_restore_gate_middleware)
