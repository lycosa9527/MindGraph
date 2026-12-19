"""
Attribute Aliyun OSS personal-knowledge bytes to schools.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from services.knowledge.vibeflow_store import VIBE_SOURCE_ROOT, vibe_owner_prefix
from services.utils.aliyun_oss_client import list_prefix, oss_credentials_configured
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.db.session_open import release_open_transaction

logger = logging.getLogger(__name__)


def parse_oss_knowledge_user_id(full_key: str, owner_prefix: str) -> int | None:
    """User id encoded in a personal-knowledge OSS object key."""
    cleaned = full_key.strip().lstrip("/")
    owner = re.escape(owner_prefix.strip().strip("/"))
    patterns = (
        re.compile(rf"^{re.escape(VIBE_SOURCE_ROOT)}/{owner}/(?P<user_id>\d+)/"),
        re.compile(rf"^{owner}/{re.escape(VIBE_SOURCE_ROOT)}/(?P<user_id>\d+)/"),
        re.compile(rf"^{owner}/knowledge/(?:toc|revisions)/(?P<user_id>\d+)/"),
    )
    for pattern in patterns:
        match = pattern.match(cleaned)
        if match is not None:
            return int(match.group("user_id"))
    return None


def _list_prefix_safe(prefix: str) -> list[dict[str, Any]]:
    """List OSS objects under prefix; empty when OSS is unavailable."""
    if not prefix or not oss_credentials_configured():
        return []
    try:
        return list(list_prefix(prefix))
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.debug("OSS list failed prefix=%s: %s", prefix, exc)
        return []


async def _user_org_map(db: AsyncSession) -> dict[int, int]:
    """Map user id to organization id for attributed members."""
    stmt = select(User.id, User.organization_id).where(User.organization_id.isnot(None))
    mapping: dict[int, int] = {}
    for user_id, org_id in (await db.execute(stmt)).all():
        if org_id is None:
            continue
        mapping[int(user_id)] = int(org_id)
    return mapping


async def org_oss_storage_by_org(db: AsyncSession) -> dict[int, dict[str, int]]:
    """Attribute personal-knowledge OSS objects to schools."""
    if not oss_credentials_configured():
        return {}
    if os.getenv("PYTEST_CURRENT_TEST"):
        return {}

    user_org = await _user_org_map(db)
    owner = vibe_owner_prefix()
    prefixes = (
        f"{VIBE_SOURCE_ROOT}/{owner}",
        f"{owner}/{VIBE_SOURCE_ROOT}",
        f"{owner}/knowledge",
    )
    await release_open_transaction(db)
    listed_groups = await asyncio.gather(*[asyncio.to_thread(_list_prefix_safe, prefix) for prefix in prefixes])

    totals: dict[int, dict[str, int]] = defaultdict(lambda: {"knowledge_oss_bytes": 0})
    seen: set[str] = set()
    for listed in listed_groups:
        for item in listed:
            key = str(item.get("key") or "")
            if not key or key in seen:
                continue
            seen.add(key)
            user_id = parse_oss_knowledge_user_id(key, owner)
            org_id = user_org.get(user_id or 0)
            size = int(item.get("size") or 0)
            if org_id is None or size <= 0:
                continue
            totals[org_id]["knowledge_oss_bytes"] += size
    return dict(totals)
