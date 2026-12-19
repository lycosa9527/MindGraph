"""
Pure rules for diagram share-link permissions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

SHARE_LINK_PERMISSIONS = (
    "specified",
    "org_view",
    "org_edit",
    "anyone_view",
    "anyone_edit",
)

TOKEN_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
TOKEN_MIN_LEN = 10
TOKEN_MAX_LEN = 16
TOKEN_LEN = 12


def normalize_share_permission(raw: str) -> str:
    """Return a known permission, or empty when the value is not allowed."""
    cleaned = (raw or "").strip()
    if cleaned in SHARE_LINK_PERMISSIONS:
        return cleaned
    return ""


def share_link_token_ok(token: str) -> bool:
    """True when the token uses the share-link alphabet and length."""
    cleaned = (token or "").strip()
    if len(cleaned) < TOKEN_MIN_LEN or len(cleaned) > TOKEN_MAX_LEN:
        return False
    return all(char in TOKEN_ALPHABET for char in cleaned)


def link_grants_edit(permission: str) -> bool:
    """True when opening this link should grant edit."""
    return permission in {"org_edit", "anyone_edit"}


def link_open_allowed(
    permission: str,
    *,
    is_owner: bool,
    already_granted: bool,
    same_org: bool,
) -> bool:
    """Whether a signed-in opener may enter through this link."""
    if is_owner or already_granted:
        return True
    if permission in {"anyone_view", "anyone_edit"}:
        return True
    if permission in {"org_view", "org_edit"}:
        return same_org
    return False
