"""
Production startup guards for authentication secrets.

Fails fast in non-debug deployments when weak defaults or missing required secrets
would expose the application.
"""

from __future__ import annotations

import logging
import os
from urllib.parse import urlparse

from config.settings import config
from services.auth.school_sso.oauth_config import (
    oauth_env_prefix,
    oauth_school_slugs,
    oauth_settings_ready,
    school_oauth_settings,
)
from services.auth.tsec.config import (
    PROVIDER_TSEC,
    requested_captcha_provider,
    tsec_credentials_ready,
)
from utils.auth.config import BAYI_DECRYPTION_KEY

logger = logging.getLogger(__name__)

_PLACEHOLDER_SUBSTRINGS = ("change-me", "changeme", "replace-me", "example", "placeholder")


def _env_truthy(name: str) -> bool:
    """True when an env flag is set to a truthy value."""
    return os.getenv(name, "").strip().lower() in ("true", "1", "yes")


def _guard_database_url() -> None:
    """Block startup when DATABASE_URL is unset in non-debug deployments."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        _fail("DATABASE_URL must be set explicitly in production (no insecure default)")


def _guard_redis_url() -> None:
    """Warn (or fail when REQUIRE_REDIS_AUTH=true) on an unauthenticated REDIS_URL."""
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url:
        return
    try:
        parsed = urlparse(redis_url)
    except ValueError:
        return
    has_auth = bool(parsed.password)
    uses_tls = parsed.scheme == "rediss"
    if has_auth or uses_tls:
        return
    if _env_truthy("REQUIRE_REDIS_AUTH"):
        _fail("REDIS_URL has no password/TLS and REQUIRE_REDIS_AUTH=true — configure authentication")
    logger.warning(
        "[SECURITY] REDIS_URL appears unauthenticated (no password/TLS). "
        "Ensure Redis is network-isolated, or set a password and REQUIRE_REDIS_AUTH=true."
    )


def _is_placeholder_secret(value: str) -> bool:
    """True when a secret looks like an env.example placeholder, not production-ready."""
    lowered = value.strip().lower()
    if not lowered:
        return True
    return any(token in lowered for token in _PLACEHOLDER_SUBSTRINGS)


def _require_strong_secret(name: str, value: str, weak_values: frozenset[str]) -> None:
    if not value or value in weak_values or _is_placeholder_secret(value):
        _fail(f"Set a strong {name} (not empty, weak defaults, or CHANGE-ME placeholders)")


def _require_non_debug() -> bool:
    return not config.debug


def _fail(message: str) -> None:
    logger.critical("[SECURITY] Startup blocked: %s", message)
    raise RuntimeError(message)


def _https_url(raw: str) -> bool:
    """True when the value is an absolute HTTPS URL."""
    parsed = urlparse((raw or "").strip())
    return parsed.scheme == "https" and bool(parsed.netloc)


def _guard_school_oauth() -> None:
    """When a school OAuth client is configured, require a complete HTTPS registration."""
    for slug in oauth_school_slugs():
        settings = school_oauth_settings(slug)
        prefix = oauth_env_prefix(slug)
        if settings is None or prefix is None:
            continue
        started = any(
            (
                settings.client_id,
                settings.client_secret,
                settings.authorize_url,
                settings.token_url,
                settings.userinfo_url,
            )
        )
        if not started:
            continue
        if not oauth_settings_ready(settings):
            _fail(
                f"{prefix}_OAUTH_CLIENT_ID, {prefix}_OAUTH_CLIENT_SECRET, "
                f"{prefix}_OAUTH_AUTHORIZE_URL, {prefix}_OAUTH_TOKEN_URL, and "
                f"{prefix}_OAUTH_USERINFO_URL must all be set together"
            )
        _require_strong_secret(f"{prefix}_OAUTH_CLIENT_SECRET", settings.client_secret, frozenset())
        if not (
            _https_url(settings.authorize_url) and _https_url(settings.token_url) and _https_url(settings.userinfo_url)
        ):
            _fail(f"{slug} OAuth endpoints must be HTTPS in production")


def _warn_removed_oauth_master_flag() -> None:
    """Leftover FEATURE_OAUTH_LOGIN no longer enables WeChat or DingTalk QR."""
    if os.getenv("FEATURE_OAUTH_LOGIN") is None:
        return
    logger.warning(
        "[SECURITY] FEATURE_OAUTH_LOGIN is removed and ignored. "
        "Set FEATURE_WECHAT_LOGIN and/or FEATURE_DINGTALK_LOGIN "
        "(both default off), then delete FEATURE_OAUTH_LOGIN from .env"
    )


def enforce_production_security_guards() -> None:
    """Raise RuntimeError when production configuration is unsafe."""
    if not _require_non_debug():
        return

    _warn_removed_oauth_master_flag()
    _guard_database_url()
    _guard_redis_url()

    if BAYI_DECRYPTION_KEY:
        # 小致 encrypts /loginByXz tokens with a fixed key. Use that value as-is.
        _require_strong_secret("BAYI_DECRYPTION_KEY", BAYI_DECRYPTION_KEY, frozenset())
    _guard_school_oauth()

    device_secret = os.getenv("DEVICE_REGISTRATION_SECRET", "").strip()
    if os.getenv("FEATURE_SMART_RESPONSE", "False").strip().lower() in ("true", "1", "yes"):
        if not device_secret:
            _fail("DEVICE_REGISTRATION_SECRET is required when FEATURE_SMART_RESPONSE=True")

    wechat_login_on = os.getenv("FEATURE_WECHAT_LOGIN", "False").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    dingtalk_login_on = os.getenv("FEATURE_DINGTALK_LOGIN", "False").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    if wechat_login_on:
        wechat_id = os.getenv("WECHAT_OAUTH_APP_ID", "").strip()
        wechat_secret = os.getenv("WECHAT_OAUTH_APP_SECRET", "").strip()
        if bool(wechat_id) ^ bool(wechat_secret):
            _fail("WECHAT_OAUTH_APP_ID and WECHAT_OAUTH_APP_SECRET must both be set (or both left empty)")
        if not wechat_id:
            logger.warning("FEATURE_WECHAT_LOGIN=True but WeChat AppID/Secret are unset; WeChat QR login stays off")
    if (wechat_login_on or dingtalk_login_on) and not os.getenv("EXTERNAL_BASE_URL", "").strip():
        logger.warning("OAuth QR is on but EXTERNAL_BASE_URL is unset; OAuth redirect URIs may fail")

    workshop_on = os.getenv("FEATURE_WORKSHOP_CHAT", "False").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    fanout_on = os.getenv("WS_REDIS_FANOUT_ENABLED", "true").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    if workshop_on and fanout_on and not os.getenv("COLLAB_FANOUT_ORIGIN_SECRET", "").strip():
        _fail(
            "COLLAB_FANOUT_ORIGIN_SECRET is required when FEATURE_WORKSHOP_CHAT=True and WebSocket fan-out is enabled"
        )

    if requested_captcha_provider() == PROVIDER_TSEC and not tsec_credentials_ready():
        _fail(
            "CAPTCHA_PROVIDER=tsec requires TENCENT_CAPTCHA_APP_ID, "
            "TENCENT_CAPTCHA_APP_SECRET_KEY, and CAM SecretId/SecretKey "
            "(TENCENT_CAPTCHA_SECRET_* or TENCENT_SMS_SECRET_*)"
        )
