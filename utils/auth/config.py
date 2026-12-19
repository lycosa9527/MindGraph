"""
Authentication Configuration for MindGraph
Author: lycosa9527
Made by: MindSpring Team

Configuration constants for authentication, JWT, and security.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# ============================================================================
# JWT Configuration
# ============================================================================

JWT_ALGORITHM = "HS256"
# Redis key for JWT secret storage
JWT_SECRET_REDIS_KEY = "jwt:secret"
# Previous secret kept during rotation so in-flight access tokens remain valid.
JWT_SECRET_PREVIOUS_REDIS_KEY = "jwt:secret:previous"
# File path for JWT secret backup (for recovery after Redis flush)
JWT_SECRET_BACKUP_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", ".jwt_secret"
)

# Access token: Short-lived (1 hour default), refreshed automatically.
# ``ACCESS_TOKEN_EXPIRY_MINUTES`` is canonical; ``JWT_EXPIRY_HOURS`` in .env is a legacy alias.
_raw_access_minutes = os.getenv("ACCESS_TOKEN_EXPIRY_MINUTES", "").strip()
_raw_jwt_hours = os.getenv("JWT_EXPIRY_HOURS", "").strip()
if _raw_access_minutes:
    ACCESS_TOKEN_EXPIRY_MINUTES = int(_raw_access_minutes)
elif _raw_jwt_hours:
    ACCESS_TOKEN_EXPIRY_MINUTES = int(_raw_jwt_hours) * 60
else:
    ACCESS_TOKEN_EXPIRY_MINUTES = 60
# Refresh token: Long-lived (7 days default), stored in httpOnly cookie
REFRESH_TOKEN_EXPIRY_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRY_DAYS", "7"))
JWT_EXPIRY_HOURS = max(1, ACCESS_TOKEN_EXPIRY_MINUTES // 60) if ACCESS_TOKEN_EXPIRY_MINUTES >= 60 else 1

# ============================================================================
# Reverse Proxy Configuration
# ============================================================================

# NPM / Docker is the supported deploy: honor X-Forwarded-For from private peers.
# Opt out with TRUSTED_PROXY_IPS=none (or off / disabled) if port 9527 is public.
_TRUSTED_PROXY_DEFAULT = "private"
_TRUSTED_PROXY_OFF = frozenset({"none", "off", "disabled", "false", "0"})


def parse_trusted_proxy_ips(raw: Optional[str]) -> list[str]:
    """Parse TRUSTED_PROXY_IPS. Unset or blank defaults to ``private``."""
    if raw is None or not raw.strip():
        return [_TRUSTED_PROXY_DEFAULT]
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        return [_TRUSTED_PROXY_DEFAULT]
    if any(part.lower() in _TRUSTED_PROXY_OFF for part in parts):
        return []
    return parts


TRUSTED_PROXY_IPS = parse_trusted_proxy_ips(os.getenv("TRUSTED_PROXY_IPS"))

_UNUSED_AUTH_ENV = (
    "AUTH_MODE",
    "ENTERPRISE_DEFAULT_ORG_CODE",
    "ENTERPRISE_DEFAULT_USER_PHONE",
    "ENTERPRISE_MODE_PUBLIC_ACK",
)
_unused_auth_env = [name for name in _UNUSED_AUTH_ENV if os.getenv(name, "").strip()]
if _unused_auth_env:
    logger.warning(
        "Unused auth env %s; JWT authentication is always on. Delete them from .env.",
        ", ".join(_unused_auth_env),
    )


def _parse_bool_env(name: str, default: bool) -> bool:
    """Parse bool env."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# When false, skip MaxMind CN check on email login (emergency off without deploy).
EMAIL_LOGIN_CN_BLOCK_ENABLED = _parse_bool_env("EMAIL_LOGIN_CN_BLOCK_ENABLED", True)

# VPN / CN transition: kick non-mainland-phone users when country flips to CN mid-session.
VPN_CN_KICKOUT_ENABLED = _parse_bool_env("VPN_CN_KICKOUT_ENABLED", False)


def _parse_int_id_allowlist(raw: str) -> set[int]:
    """Comma-separated user IDs for VPN CN kick-out bypass (support / testing)."""
    result: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.add(int(part))
        except ValueError:
            logger.warning("Invalid user id in VPN_CN_KICKOUT_ALLOWLIST_USER_IDS: %s", part)
    return result


VPN_CN_KICKOUT_ALLOWLIST_USER_IDS = _parse_int_id_allowlist(os.getenv("VPN_CN_KICKOUT_ALLOWLIST_USER_IDS", "").strip())

# Invite, SMS/email registration, overseas email signup, quick-register workshop links
REGISTRATION_ENABLED = _parse_bool_env("REGISTRATION_ENABLED", True)

# ============================================================================
# Bayi / 小致 jump configuration
# ============================================================================

BAYI_DECRYPTION_KEY = os.getenv("BAYI_DECRYPTION_KEY", "").strip()
BAYI_DEFAULT_ORG_CODE = os.getenv("BAYI_DEFAULT_ORG_CODE", "BAYI-001").strip()
# Allow 10 seconds clock skew tolerance
BAYI_CLOCK_SKEW_TOLERANCE = int(os.getenv("BAYI_CLOCK_SKEW_TOLERANCE", "10"))


def _parse_optional_positive_int(env_name: str) -> Optional[int]:
    """Parse a positive int from env, or None if unset/invalid."""
    raw = os.getenv(env_name)
    if raw is None or not str(raw).strip():
        return None
    try:
        value = int(str(raw).strip())
    except ValueError:
        logger.warning("Invalid integer for %s: %r", env_name, raw)
        return None
    if value <= 0:
        logger.warning("%s must be a positive integer, got %r", env_name, raw)
        return None
    return value


BAYI_DEFAULT_ORG_ID = _parse_optional_positive_int("BAYI_DEFAULT_ORG_ID")
_bayi_sso_display_raw = os.getenv("BAYI_SSO_DEFAULT_DISPLAY_NAME", "八一用户")
BAYI_SSO_DEFAULT_DISPLAY_NAME = (
    _bayi_sso_display_raw.strip() if _bayi_sso_display_raw and str(_bayi_sso_display_raw).strip() else "八一用户"
)

# ============================================================================
# School SSO portal (校外登录)
# ============================================================================


def _parse_positive_int_env(env_name: str, default: int) -> int:
    """Parse a positive int env value, falling back to ``default``."""
    raw = os.getenv(env_name, str(default))
    try:
        value = int(str(raw).strip())
    except ValueError:
        logger.warning("Invalid integer for %s: %r", env_name, raw)
        return default
    if value <= 0:
        logger.warning("%s must be a positive integer, got %r", env_name, raw)
        return default
    return value


def _parse_positive_float_env(env_name: str, default: float) -> float:
    """Parse a positive float env value, falling back to ``default``."""
    raw = os.getenv(env_name, str(default))
    try:
        value = float(str(raw).strip())
    except ValueError:
        logger.warning("Invalid float for %s: %r", env_name, raw)
        return default
    if value <= 0:
        logger.warning("%s must be a positive number, got %r", env_name, raw)
        return default
    return value


SCHOOL_SSO_COOKIE_DAYS = _parse_positive_int_env("SCHOOL_SSO_COOKIE_DAYS", 30)
YANNAN_USERINFO_URL = os.getenv("YANNAN_USERINFO_URL", "").strip()
YANNAN_DEFAULT_ORG_CODE = os.getenv("YANNAN_DEFAULT_ORG_CODE", "YANNAN-001").strip() or "YANNAN-001"
_yannan_org_name_raw = os.getenv("YANNAN_ORG_DISPLAY_NAME", "雁南小学")
YANNAN_ORG_DISPLAY_NAME = (
    _yannan_org_name_raw.strip() if _yannan_org_name_raw and str(_yannan_org_name_raw).strip() else "雁南小学"
)
YANNAN_USERINFO_TOKEN_MODE = os.getenv("YANNAN_USERINFO_TOKEN_MODE", "bearer").strip() or "bearer"
YANNAN_USERINFO_TOKEN_PARAM = os.getenv("YANNAN_USERINFO_TOKEN_PARAM", "token").strip() or "token"
YANNAN_USERINFO_METHOD = os.getenv("YANNAN_USERINFO_METHOD", "GET").strip().upper() or "GET"
YANNAN_USERINFO_TIMEOUT_SECONDS = _parse_positive_float_env("YANNAN_USERINFO_TIMEOUT_SECONDS", 8.0)
SCHOOL_SSO_JOIN_WECOM_QR_URL = os.getenv("SCHOOL_SSO_JOIN_WECOM_QR_URL", "").strip()
SCHOOL_SSO_JOIN_MP_QR_URL = os.getenv("SCHOOL_SSO_JOIN_MP_QR_URL", "").strip()


def _parse_admin_user_ids(raw: str) -> frozenset[int]:
    """Comma-separated positive user primary keys for env-based admin access."""
    result: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            value = int(part)
        except ValueError:
            logger.warning("Invalid user id in ADMIN_USER_IDS: %s", part)
            continue
        if value <= 0:
            logger.warning("ADMIN_USER_IDS entries must be positive integers, got %s", part)
            continue
        result.add(value)
    return frozenset(result)


# ============================================================================
# Admin Configuration
# ============================================================================

ADMIN_PHONES = os.getenv("ADMIN_PHONES", "").split(",")

# Comma-separated users.id values granting admin (alongside ADMIN_PHONES).
ADMIN_USER_IDS = _parse_admin_user_ids(os.getenv("ADMIN_USER_IDS", "").strip())

# ============================================================================
# Security Configuration
# ============================================================================

MAX_LOGIN_ATTEMPTS = 10
MAX_CAPTCHA_ATTEMPTS = 30
LOCKOUT_DURATION_MINUTES = 5
RATE_LIMIT_WINDOW_MINUTES = 15
CAPTCHA_SESSION_COOKIE_NAME = "captcha_session"

# bcrypt configuration
BCRYPT_ROUNDS = 12
