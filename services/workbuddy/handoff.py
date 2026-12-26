"""Mint WorkBuddy embed handoff URLs for the in-app browser.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import quote, urlencode

from services.auth.embed_session_handoff import (
    EMBED_CLIENT_WORKBUDDY,
    create_embed_handoff,
    sanitize_embed_next_path,
)
from utils.public_https_url import public_background_base_url

logger = logging.getLogger(__name__)


async def mint_workbuddy_open_url(
    user_id: int,
    next_path: str,
    *,
    public_base: Optional[str] = None,
) -> Optional[str]:
    """Return a one-time complete URL that logs the in-app browser in."""
    code = await create_embed_handoff(int(user_id))
    if not code:
        logger.warning("[WorkBuddy] embed handoff mint failed user=%s", user_id)
        return None
    origin = (public_base or public_background_base_url() or "").rstrip("/")
    if not origin:
        logger.warning("[WorkBuddy] public origin missing; using loopback handoff")
        origin = "http://127.0.0.1:9527"
    safe_next = sanitize_embed_next_path(next_path)
    query = urlencode(
        {
            "handoff": code,
            "next": safe_next,
            "embed": EMBED_CLIENT_WORKBUDDY,
        },
        quote_via=quote,
    )
    return f"{origin}/api/auth/embed/complete?{query}"
