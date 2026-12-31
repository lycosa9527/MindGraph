"""Feature flags and other application settings.

This module provides feature flags and miscellaneous configuration properties.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from typing import TYPE_CHECKING, Any

logger = logging.getLogger(__name__)


class FeaturesConfigMixin:
    """Mixin class for feature flags and other settings.

    This mixin expects the class to inherit from BaseConfig or provide
    a _get_cached_value method.
    """

    if TYPE_CHECKING:

        def _get_cached_value(self, _key: str, _default: Any = None) -> Any:
            """Type stub: method provided by BaseConfig."""
            return None

    @property
    def FEATURE_MINDMATE(self):
        """Enable MindMate AI Assistant button (experimental feature)."""
        return self._get_cached_value("FEATURE_MINDMATE", "False").lower() == "true"

    @property
    def FEATURE_MINDAGENT(self):
        """Enable the MindAgent teaching workspace.

        Disabled by default while the module is in development. Set
        FEATURE_MINDAGENT=True in .env to enable. When off, /mindagent and
        /api/mindagent stay closed.
        """
        return self._get_cached_value("FEATURE_MINDAGENT", "False").lower() == "true"

    @property
    def FEATURE_TEACHING_WORKSPACE(self):
        """Enable AI工作坊 (teaching workspace).

        Disabled by default. Set FEATURE_TEACHING_WORKSPACE=True in .env to
        enable. When off, /teaching-workspace and /api/teaching-workspace stay
        closed. Saving pages to 我的作品库 still follows FEATURE_AI_COURSE_RESOURCE.
        """
        return self._get_cached_value("FEATURE_TEACHING_WORKSPACE", "False").lower() == "true"

    @property
    def FEATURE_KITTY_WS_ENABLED(self):
        """Kitty Agent is a core module; its WebSocket is always served."""
        return True

    @property
    def FEATURE_KNOWLEDGE_SPACE(self):
        """Enable Personal Knowledge Space (RAG) feature.

        Disabled by default. Set FEATURE_KNOWLEDGE_SPACE=True in .env to enable.
        Stores markdown on Aliyun OSS for VibeFlow. Ingest runs on Celery.
        """
        return self._get_cached_value("FEATURE_KNOWLEDGE_SPACE", "False").lower() == "true"

    @property
    def FEATURE_SHOWCASE(self):
        """Enable Showcase (案例广场) moderated public case gallery.

        Enabled by default. Set FEATURE_SHOWCASE=False in .env to disable.
        """
        return self._get_cached_value("FEATURE_SHOWCASE", "True").lower() == "true"

    @property
    def FEATURE_ZHIHUI(self):
        """Enable ZhiHui (智绘) text-to-image history module.

        Enabled by default. UI is admin-only for now; set FEATURE_ZHIHUI=False to hide.
        """
        return self._get_cached_value("FEATURE_ZHIHUI", "True").lower() == "true"

    @property
    def FEATURE_MIND_CLASSROOM_SLIDE_DECK(self):
        """Enable 思维讲堂 幻灯片讲解 (AI slide lecture).

        Disabled by default until the feature ships. The option stays visible
        but greyed out. Set FEATURE_MIND_CLASSROOM_SLIDE_DECK=True to enable.
        """
        return self._get_cached_value("FEATURE_MIND_CLASSROOM_SLIDE_DECK", "False").lower() == "true"

    @property
    def FEATURE_LIBRARY(self):
        """Enable Library (图书馆) PDF viewing feature with danmaku comments.

        Disabled by default. Set FEATURE_LIBRARY=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_LIBRARY", "False").lower() == "true"

    @property
    def FEATURE_WECHAT_LOGIN(self):
        """Enable platform-wide WeChat QR login (Open Platform 网站应用).

        Off by default. WeChat allows one callback domain, so only production
        should set FEATURE_WECHAT_LOGIN=True plus WECHAT_OAUTH_APP_ID / SECRET.
        """
        return self._get_cached_value("FEATURE_WECHAT_LOGIN", "False").lower() == "true"

    @property
    def FEATURE_DINGTALK_LOGIN(self):
        """Enable per-school DingTalk QR login.

        Off by default. Set FEATURE_DINGTALK_LOGIN=True in production .env.
        Each school still needs AppKey/Secret in 组织管理.
        """
        return self._get_cached_value("FEATURE_DINGTALK_LOGIN", "False").lower() == "true"

    @property
    def OVERSEAS_SIMPLIFIED_CHINESE(self) -> bool:
        """Let overseas email accounts use Simplified Chinese.

        Off by default. Those accounts stay marked in the database, and every
        picker, prompt, and AI path follows that mark. Set
        OVERSEAS_SIMPLIFIED_CHINESE=true to turn Simplified Chinese back on
        for all of them without a migration.
        """
        return self._get_cached_value("OVERSEAS_SIMPLIFIED_CHINESE", "False").lower() == "true"

    @property
    def FEATURE_WORD_ADDIN(self):
        """Show the Word add-in download in Account and serve the deploy zip.

        Disabled by default. Set FEATURE_WORD_ADDIN=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_WORD_ADDIN", "False").lower() == "true"

    @property
    def WECHAT_OAUTH_APP_ID(self) -> str:
        """WeChat Open Platform 网站应用 AppID for OAuth QR login."""
        return (self._get_cached_value("WECHAT_OAUTH_APP_ID", "") or "").strip()

    @property
    def WECHAT_OAUTH_APP_SECRET(self) -> str:
        """WeChat Open Platform 网站应用 AppSecret for OAuth QR login."""
        return (self._get_cached_value("WECHAT_OAUTH_APP_SECRET", "") or "").strip()

    @property
    def FEATURE_SMART_RESPONSE(self):
        """Enable Smart Response (智回) ESP32 watch teacher interface.

        Disabled by default. Set FEATURE_SMART_RESPONSE=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_SMART_RESPONSE", "False").lower() == "true"

    @property
    def FEATURE_TEACHER_USAGE(self):
        """Enable Teacher Usage (教师使用度) admin analytics dashboard.

        Disabled by default. Set FEATURE_TEACHER_USAGE=True in .env to enable.
        Admin-only feature for teacher engagement classification.
        """
        return self._get_cached_value("FEATURE_TEACHER_USAGE", "False").lower() == "true"

    @property
    def FEATURE_WORKSHOP_CHAT(self):
        """Enable Workshop Chat (研习社) school-scoped communication system.

        Disabled by default. Set FEATURE_WORKSHOP_CHAT=True in .env to enable.
        Provides channels, topics, and DMs for teacher collaboration.
        """
        return self._get_cached_value("FEATURE_WORKSHOP_CHAT", "False").lower() == "true"

    @property
    def FEATURE_TRAINING(self):
        """Enable org training follow (instructor pull).

        Disabled by default. Set FEATURE_TRAINING=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_TRAINING", "False").lower() == "true"

    @property
    def FEATURE_CERTIFICATION(self):
        """Enable the teacher certification exam (question bank, per-person papers).

        Disabled by default. Set FEATURE_CERTIFICATION=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_CERTIFICATION", "False").lower() == "true"

    @property
    def FEATURE_VOD(self):
        """Enable the admin online video library (在线视频库).

        Disabled by default. Set FEATURE_VOD=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_VOD", "False").lower() == "true"

    @property
    def FEATURE_CLIP_TEACHING(self):
        """Enable sidebar clip teaching (切片式教学).

        Disabled by default. Set FEATURE_CLIP_TEACHING=True in .env to enable.
        Playback uses the same Tencent VOD credentials as the online library.
        """
        return self._get_cached_value("FEATURE_CLIP_TEACHING", "False").lower() == "true"

    @property
    def FEATURE_STUDENT_LEARNING_SPACE(self):
        """Enable classroom Learning Space (student accounts / homework).

        Enabled by default. Set FEATURE_STUDENT_LEARNING_SPACE=False in .env to disable.
        """
        return self._get_cached_value("FEATURE_STUDENT_LEARNING_SPACE", "True").lower() == "true"

    @property
    def WORKSHOP_CHAT_PREVIEW_ORG_IDS(self) -> frozenset[int]:
        """Organization IDs allowed to use Workshop Chat (研习社).

        Comma-separated integers (e.g. ``5`` or ``5,12``). When
        ``FEATURE_WORKSHOP_CHAT`` is on and no DB grant row exists, only
        members of these orgs (plus superadmins) can see the module.

        Empty by default (superadmins only).
        """
        raw = str(self._get_cached_value("WORKSHOP_CHAT_PREVIEW_ORG_IDS", "") or "")
        result: list[int] = []
        for part in raw.split(","):
            part_stripped = part.strip()
            if not part_stripped:
                continue
            try:
                result.append(int(part_stripped))
            except ValueError:
                logger.warning(
                    "Invalid org id in WORKSHOP_CHAT_PREVIEW_ORG_IDS: %s",
                    part_stripped,
                )
        return frozenset(result)

    @property
    def FEATURE_MCP_HTTP(self):
        """Gate Model Context Protocol (Streamable HTTP) at /api/mcp.

        Route is always mounted; feature_flag_gate returns 404 when false.
        Disabled by default. Clients need Bearer mgat_ + X-MG-Account.
        """
        return self._get_cached_value("FEATURE_MCP_HTTP", "False").lower() == "true"

    @property
    def FEATURE_MARKETS(self):
        """Enable the Market (市场) catalog.

        Thinking-coin Alipay packs keep /api/markets up when FEATURE_THINKING_COINS
        is on, even if this flag is off. Disabled by default.
        """
        return self._get_cached_value("FEATURE_MARKETS", "False").lower() == "true"

    @property
    def FEATURE_MINDBOT(self):
        """Enable MindBot (DingTalk HTTP robot ↔ per-org Dify).

        Enabled by default. Set FEATURE_MINDBOT=False in .env to disable.
        """
        return self._get_cached_value("FEATURE_MINDBOT", "True").lower() == "true"

    @property
    def FEATURE_MINDMATE_EXPORT(self):
        """Enable the MindMate 记录导出 admin subtab (view/export Dify conversation history).

        Disabled by default. Set FEATURE_MINDMATE_EXPORT=True in .env to enable.
        Per-org rollout is additionally gated via feature_org_access.
        """
        return self._get_cached_value("FEATURE_MINDMATE_EXPORT", "False").lower() == "true"

    @property
    def FEATURE_THINKING_COINS(self):
        """Enable thinking coin (思维币) wallet for trial-tier org members.

        Disabled by default. Set FEATURE_THINKING_COINS=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_THINKING_COINS", "False").lower() == "true"

    @property
    def FEATURE_AUTH_PIXEL_BATTLE(self):
        """Enable retro pixel-art battle background on /auth (test / easter-egg).

        Disabled by default. Set FEATURE_AUTH_PIXEL_BATTLE=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_AUTH_PIXEL_BATTLE", "False").lower() == "true"

    @property
    def FEATURE_AI_COURSE_RESOURCE(self):
        """Enable AI course resources (AI课程资源) in My library.

        Disabled by default. Set FEATURE_AI_COURSE_RESOURCE=True in .env to enable.
        """
        return self._get_cached_value("FEATURE_AI_COURSE_RESOURCE", "False").lower() == "true"

    @property
    def FEATURE_CONCEPT_MAP(self):
        """Enable concept maps (概念图) for new canvases and generation.

        Disabled by default. The gallery still shows 概念图; a new blank canvas
        stays closed until FEATURE_CONCEPT_MAP=True. Saved diagrams and file
        import still open.
        """
        return self._get_cached_value("FEATURE_CONCEPT_MAP", "False").lower() == "true"

    @property
    def FEATURE_TEST_SERVER_BANNER(self):
        """Enable SwissWarningModal + diagonal watermark on the test deployment.

        Disabled by default. Set FEATURE_TEST_SERVER_BANNER=True on the test server
        so visitors see SwissWarningModal (once/day + on login + always on /auth) and a persistent
        watermark, with a jump link to production (www.mindspringedu.com).

        Frontend: frontend/src/components/common/SwissWarningModal.vue
        """
        return self._get_cached_value("FEATURE_TEST_SERVER_BANNER", "False").lower() == "true"

    @property
    def MINDBOT_DIFY_HEALTH_BASE_URL(self) -> str:
        """Dify app API base (no trailing slash) for admin GET /parameters probe."""
        raw = (
            self._get_cached_value(
                "MINDBOT_DIFY_HEALTH_BASE_URL",
                "https://dify.mindspringedu.com/v1",
            )
            or ""
        ).strip()
        return raw.rstrip("/")

    @property
    def MINDBOT_DIFY_HEALTH_API_KEY(self) -> str:
        """App API key for MindBot admin Dify online probe (Bearer). Keep server-side only."""
        return (self._get_cached_value("MINDBOT_DIFY_HEALTH_API_KEY", "") or "").strip()

    @property
    def DEFAULT_LANGUAGE(self):
        """Default UI language (en/zh/az)."""
        lang = self._get_cached_value("DEFAULT_LANGUAGE", "zh").lower()
        if lang not in ["en", "zh", "az"]:
            logger.warning("Invalid DEFAULT_LANGUAGE '%s', using 'zh'", lang)
            return "zh"
        return lang

    @property
    def WECHAT_QR_IMAGE(self):
        """WeChat group QR code image filename (stored in static/qr/ folder)."""
        return self._get_cached_value("WECHAT_QR_IMAGE", "")

    @property
    def GRAPH_LANGUAGE(self):
        """Language for graph generation (zh/en)."""
        return self._get_cached_value("GRAPH_LANGUAGE", "zh")

    @property
    def WATERMARK_TEXT(self):
        """Watermark text displayed on generated graphs."""
        return self._get_cached_value("WATERMARK_TEXT", "MindGraph")
