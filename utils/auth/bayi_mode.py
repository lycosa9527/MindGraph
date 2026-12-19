"""
Bayi / 小致 jump authentication for MindGraph
Author: lycosa9527
Made by: MindSpring Team

Bayi token decryption and validation functions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import base64
import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote
from uuid import UUID

from services.utils.error_types import BACKGROUND_INFRA_ERRORS

AES: Any = None
unpad: Any = None

try:
    from Crypto.Cipher import AES as _AES
    from Crypto.Util.Padding import unpad as _unpad

    AES = _AES
    unpad = _unpad
except ImportError:
    pass

from utils.cn_mobile import is_cn_mainland_mobile

from .config import BAYI_CLOCK_SKEW_TOLERANCE, BAYI_SSO_DEFAULT_DISPLAY_NAME

logger = logging.getLogger(__name__)

# Versioned AES-GCM tokens use this prefix (legacy ECB tokens have no prefix).
_BAYI_GCM_PREFIX = "gcm1."


def _derive_bayi_secret_key(key: str) -> bytes:
    """Generate secret key using SHA256 (same as CryptoJS)."""
    return hashlib.sha256(key.encode("utf-8")).digest()


def _decrypt_bayi_token_ecb(token: str, secret_key: bytes) -> dict:
    """Decrypt legacy AES-ECB bayi token (CryptoJS compatible)."""
    if AES is None or unpad is None:
        raise ValueError(
            "pycryptodome is required for bayi token decryption. Install with: pip install pycryptodome",
        )

    try:
        encrypted_bytes = base64.b64decode(token, validate=True)
        logger.debug(
            "Base64 decoded successfully - encrypted bytes length: %d",
            len(encrypted_bytes),
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("Base64 decode failed: %s, token preview: %s", exc, token[:50])
        raise ValueError(f"Invalid base64 token: {str(exc)}") from exc

    cipher = AES.new(secret_key, AES.MODE_ECB)
    decrypted_bytes = cipher.decrypt(encrypted_bytes)
    logger.debug("Decryption successful - decrypted bytes length: %d", len(decrypted_bytes))

    try:
        decrypted_text = unpad(decrypted_bytes, AES.block_size).decode("utf-8")
        logger.debug("Unpadded successfully - decrypted text length: %d", len(decrypted_text))
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("Unpad failed: %s, decrypted bytes preview: %s", exc, decrypted_bytes[:50])
        raise ValueError(f"Padding removal failed: {str(exc)}") from exc

    try:
        result = json.loads(decrypted_text)
        logger.debug("JSON parsed successfully - keys: %s", list(result.keys()))
        return result
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("JSON parse failed: %s, decrypted text: %s", exc, decrypted_text[:200])
        raise ValueError(f"Invalid JSON in token: {str(exc)}") from exc


def _decrypt_bayi_token_gcm(token: str, secret_key: bytes) -> dict:
    """Decrypt versioned AES-GCM bayi token (nonce || ciphertext+tag, base64)."""
    if AES is None:
        raise ValueError(
            "pycryptodome is required for bayi token decryption. Install with: pip install pycryptodome",
        )

    try:
        raw = base64.b64decode(token, validate=True)
    except BACKGROUND_INFRA_ERRORS as exc:
        raise ValueError(f"Invalid base64 token: {str(exc)}") from exc

    nonce_size = 12
    if len(raw) <= nonce_size + 16:
        raise ValueError("GCM token too short")

    nonce = raw[:nonce_size]
    tag = raw[-16:]
    encrypted = raw[nonce_size:-16]
    cipher = AES.new(secret_key, AES.MODE_GCM, nonce=nonce)
    try:
        decrypted_text = cipher.decrypt_and_verify(encrypted, tag).decode("utf-8")
    except BACKGROUND_INFRA_ERRORS as exc:
        raise ValueError(f"GCM decryption failed: {str(exc)}") from exc

    try:
        return json.loads(decrypted_text)
    except BACKGROUND_INFRA_ERRORS as exc:
        raise ValueError(f"Invalid JSON in token: {str(exc)}") from exc


def decrypt_bayi_token(encrypted_token: str, key: str) -> dict:
    """
    Decrypt bayi token using AES-ECB mode (compatible with CryptoJS)

    Args:
        encrypted_token: URL-encoded encrypted token string
        key: Decryption key (will be hashed with SHA256)

    Returns:
        Decrypted JSON object as dict

    Raises:
        ValueError: If decryption fails or token is invalid
    """
    if AES is None:
        raise ValueError(
            "pycryptodome is required for bayi token decryption. Install with: pip install pycryptodome",
        )

    try:
        # Decode URL encoding
        token = unquote(encrypted_token)
        logger.debug(
            "Decrypting bayi token - length: %d, ends with '==': %s",
            len(token),
            token.endswith("=="),
        )

        secret_key = _derive_bayi_secret_key(key)

        if token.startswith(_BAYI_GCM_PREFIX):
            return _decrypt_bayi_token_gcm(token[len(_BAYI_GCM_PREFIX) :], secret_key)

        return _decrypt_bayi_token_ecb(token, secret_key)
    except ValueError as value_error:
        raise value_error
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("Bayi token decryption failed: %s", exc, exc_info=True)
        raise ValueError(f"Invalid token: {str(exc)}") from exc


def validate_bayi_token_body(body: dict) -> bool:
    """
    Validate decrypted bayi token body

    Checks:
    - body.from === 'bayi'
    - timestamp is within last 5 minutes (with clock skew tolerance)
    - userId is present and non-empty (SSO subject / stable user key)

    Args:
        body: Decrypted token body

    Returns:
        True if valid, False otherwise
    """
    if not isinstance(body, dict):
        return False

    # Check 'from' field
    if body.get("from") != "bayi":
        logger.warning(
            "Bayi token validation failed: 'from' field is '%s', expected 'bayi'",
            body.get("from"),
        )
        return False

    # Check timestamp (must be within last 5 minutes)
    timestamp = body.get("timestamp")
    if not timestamp:
        logger.warning("Bayi token validation failed: missing timestamp")
        return False

    try:
        # Convert timestamp to datetime (Unix timestamps are always UTC)
        if isinstance(timestamp, (int, float)):
            token_time = datetime.utcfromtimestamp(timestamp)
        elif isinstance(timestamp, str):
            try:
                token_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if token_time.tzinfo is None:
                    token_time = token_time.replace(tzinfo=None)
            except ValueError:
                token_time = datetime.utcfromtimestamp(float(timestamp))
        else:
            logger.warning(
                "Bayi token validation failed: invalid timestamp type: %s",
                type(timestamp),
            )
            return False

        now = datetime.now(tz=UTC)
        if token_time.tzinfo is None:
            token_time_utc = token_time.replace(tzinfo=UTC)
        else:
            token_time_utc = token_time.astimezone(UTC)
        time_diff = (now - token_time_utc).total_seconds()

        logger.debug(
            "Timestamp validation - now (UTC): %s, token_time (UTC): %s, diff: %ds (%.1f minutes)",
            now,
            token_time_utc,
            time_diff,
            time_diff / 60,
        )

        # Allow tokens slightly in the future (within clock skew tolerance)
        if time_diff < -BAYI_CLOCK_SKEW_TOLERANCE:
            logger.warning(
                "Bayi token validation failed: timestamp is too far in the future "
                "(diff: %ds, tolerance: %ds, now: %s, token_time: %s)",
                time_diff,
                BAYI_CLOCK_SKEW_TOLERANCE,
                now,
                token_time_utc,
            )
            return False

        if time_diff < 0:
            logger.debug(
                "Bayi token timestamp is slightly in the future but within tolerance (diff: %ds, tolerance: %ds)",
                time_diff,
                BAYI_CLOCK_SKEW_TOLERANCE,
            )

        if time_diff > 300:  # 5 minutes = 300 seconds
            logger.debug(
                "Bayi token validation failed: timestamp expired "
                "(diff: %ds = %.1f minutes, now: %s, token_time: %s) - "
                "expected when token is old",
                time_diff,
                time_diff / 60,
                now,
                token_time_utc,
            )
            return False

        raw_uid = body.get("userId")
        if raw_uid is None:
            logger.warning("Bayi token validation failed: missing userId")
            return False
        if isinstance(raw_uid, (int, float)):
            user_id_str = str(raw_uid).strip()
        elif isinstance(raw_uid, str):
            user_id_str = raw_uid.strip()
        else:
            logger.warning(
                "Bayi token validation failed: invalid userId type: %s",
                type(raw_uid),
            )
            return False
        if not user_id_str:
            logger.warning("Bayi token validation failed: empty userId")
            return False

        logger.debug("Timestamp validation passed - diff: %ds", time_diff)
        return True
    except BACKGROUND_INFRA_ERRORS as e:
        logger.error("Bayi token timestamp validation error: %s", e)
        return False


def canonical_bayi_subject(raw: object) -> str:
    """Store a UUID userId in one lowercase form. Other ids stay trimmed text."""
    text = str(raw).strip() if raw is not None else ""
    try:
        return str(UUID(text))
    except (ValueError, AttributeError, TypeError):
        return text


def same_account_key(left: str | None, right: str | None) -> bool:
    """True when two stored ids are the same userId, including UUID letter case."""
    first = (left or "").strip()
    second = (right or "").strip()
    if not first or not second:
        return False
    if first == second:
        return True
    return canonical_bayi_subject(first) == canonical_bayi_subject(second)


def is_bayi_sso_phone(phone: str | None) -> bool:
    """True when this phone column holds a Bayi jump-in userId, not a mobile number."""
    text = (phone or "").strip()
    if not text:
        return False
    try:
        UUID(text)
    except ValueError:
        return False
    return True


def is_admin_account_phone(phone: str | None) -> bool:
    """Mainland mobile, a Bayi SSO userId, or a school-portal synthetic phone."""
    text = (phone or "").strip()
    return is_cn_mainland_mobile(text) or is_bayi_sso_phone(text) or text.startswith("sso.")


def is_bayi_placeholder_display_name(name: str | None) -> bool:
    """True when the shared Bayi default name is still stored instead of a real one."""
    return (name or "").strip() == BAYI_SSO_DEFAULT_DISPLAY_NAME


def user_needs_display_name(name: str | None, phone: str | None = None) -> bool:
    """Bayi SSO accounts with no real name should be asked before they join lists."""
    text = (phone or "").strip()
    if not is_bayi_sso_phone(text) and not text.startswith("sso.bayi."):
        return False
    stripped = (name or "").strip()
    return not stripped or stripped == BAYI_SSO_DEFAULT_DISPLAY_NAME
