"""
Runtime feature-flag gate for HTTP requests.

After reloading .env into the process, ``config.FEATURE_*`` may change while
routers registered at startup remain mounted. This middleware blocks requests
to feature-specific URL prefixes when the corresponding flag is false.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from fastapi import Request
from starlette.responses import JSONResponse

from config.settings import config

# Longest prefix first (most specific match).
_PATH_FLAG_ATTRS: tuple[tuple[str, str], ...] = (
    ("/api/auth/admin/teacher-usage", "FEATURE_TEACHER_USAGE"),
    ("/api/knowledge-space", "FEATURE_KNOWLEDGE_SPACE"),
    ("/api/showcase", "FEATURE_SHOWCASE"),
    ("/api/library", "FEATURE_LIBRARY"),
    ("/api/my-library/course-resources", "FEATURE_AI_COURSE_RESOURCE"),
    ("/c", "FEATURE_AI_COURSE_RESOURCE"),
    ("/api/devices", "FEATURE_SMART_RESPONSE"),
    ("/api/workshop-chat", "FEATURE_WORKSHOP_CHAT"),
    ("/api/ws/workshop-chat", "FEATURE_WORKSHOP_CHAT"),
    ("/api/mindbot", "FEATURE_MINDBOT"),
    ("/api/mindagent", "FEATURE_MINDAGENT"),
    ("/api/teaching-workspace", "FEATURE_TEACHING_WORKSPACE"),
    ("/api/ws/training-remote", "FEATURE_TRAINING"),
    ("/api/training", "FEATURE_TRAINING"),
    ("/api/certification", "FEATURE_CERTIFICATION"),
    ("/api/vod", "FEATURE_VOD"),
    ("/api/clip-teaching", "FEATURE_CLIP_TEACHING"),
    ("/api/learning-space", "FEATURE_STUDENT_LEARNING_SPACE"),
    ("/api/auth/oauth/wechat", "FEATURE_WECHAT_LOGIN"),
    ("/api/auth/oauth/dingtalk", "FEATURE_DINGTALK_LOGIN"),
    ("/api/downloads/mindgraph-word-addin", "FEATURE_WORD_ADDIN"),
    ("/api/mcp", "FEATURE_MCP_HTTP"),
)

_OAUTH_SHARED_PREFIX = "/api/auth/oauth"
_MARKETS_PREFIX = "/api/markets"
_PACKED_ROLE_ASSET_PREFIX = "/api/training/assets/roles/"
# DashScope fetches hosted lesson/File Center audio with no session. Video
# lesson export is not gated on FEATURE_KNOWLEDGE_SPACE, so this route must
# stay reachable when File Center is off.
_AUDIO_FETCH_PREFIX = "/api/knowledge-space/audio-fetch"


def _feature_enabled(attr_name: str) -> bool:
    """Feature enabled."""
    return bool(getattr(config, attr_name, False))


def _path_matches_prefix(path: str, prefix: str) -> bool:
    """Match a route prefix on a path-segment boundary."""
    return path == prefix or path.startswith(f"{prefix}/")


def _oauth_shared_enabled() -> bool:
    """Shared /providers and /links stay up if either OAuth provider is on."""
    return _feature_enabled("FEATURE_DINGTALK_LOGIN") or _feature_enabled("FEATURE_WECHAT_LOGIN")


def _markets_payments_enabled() -> bool:
    """Markets catalog or thinking-coin Alipay checkout keeps /api/markets up."""
    return _feature_enabled("FEATURE_MARKETS") or _feature_enabled("FEATURE_THINKING_COINS")


async def feature_flag_gate(request: Request, call_next):
    """Return 404 JSON when a gated path is used but its feature is off."""
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    if _path_matches_prefix(path, _AUDIO_FETCH_PREFIX):
        return await call_next(request)
    if path.startswith(_PACKED_ROLE_ASSET_PREFIX):
        if _feature_enabled("FEATURE_TRAINING") or _feature_enabled("FEATURE_WORKSHOP_CHAT"):
            return await call_next(request)
        return JSONResponse(
            status_code=404,
            content={"detail": "Feature is disabled"},
        )
    if _path_matches_prefix(path, _MARKETS_PREFIX) and not _markets_payments_enabled():
        return JSONResponse(
            status_code=404,
            content={"detail": "Feature is disabled"},
        )
    for prefix, attr in _PATH_FLAG_ATTRS:
        if _path_matches_prefix(path, prefix) and not _feature_enabled(attr):
            return JSONResponse(
                status_code=404,
                content={"detail": "Feature is disabled"},
            )
    if _path_matches_prefix(path, _OAUTH_SHARED_PREFIX) and not _oauth_shared_enabled():
        return JSONResponse(
            status_code=404,
            content={"detail": "Feature is disabled"},
        )
    return await call_next(request)
