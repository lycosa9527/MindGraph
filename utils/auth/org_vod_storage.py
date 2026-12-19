"""
Attribute Tencent VOD media bytes to schools.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import os
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.vod import VodMedia
from services.features.vod.credentials import load_tencent_vod_credentials, vod_credentials_configured
from services.features.vod.vod_api import TencentVodApiError, describe_media_infos, parse_media_info_set
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.db.session_open import release_open_transaction

logger = logging.getLogger(__name__)

_VOD_BATCH_SIZE = 19


def size_bytes_from_media_info(info: dict[str, Any]) -> int:
    """Byte size from DescribeMediaInfos MetaData.Size."""
    metadata = info.get("MetaData")
    if not isinstance(metadata, dict):
        return 0
    size = metadata.get("Size")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    return 0


def _file_id_from_media_info(info: dict[str, Any]) -> str | None:
    """FileId from a DescribeMediaInfos item."""
    raw = info.get("FileId")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    basic = info.get("BasicInfo")
    if isinstance(basic, dict):
        nested = basic.get("Vid") or basic.get("FileId")
        if isinstance(nested, str) and nested.strip():
            return nested.strip()
    return None


async def _catalog_file_orgs(db: AsyncSession) -> dict[str, int]:
    """Map VOD FileId and cover FileId to organization ids."""
    stmt = select(VodMedia.file_id, VodMedia.cover_file_id, VodMedia.organization_id)
    mapping: dict[str, int] = {}
    for file_id, cover_file_id, org_id in (await db.execute(stmt)).all():
        if org_id is None:
            continue
        if file_id:
            mapping[str(file_id)] = int(org_id)
        if cover_file_id:
            mapping[str(cover_file_id)] = int(org_id)
    return mapping


async def org_vod_storage_by_org(db: AsyncSession) -> dict[int, dict[str, int]]:
    """Attribute catalogued VOD media sizes to schools."""
    if not vod_credentials_configured():
        return {}
    if os.getenv("PYTEST_CURRENT_TEST"):
        return {}

    file_org = await _catalog_file_orgs(db)
    if not file_org:
        return {}
    await release_open_transaction(db)

    try:
        credentials = load_tencent_vod_credentials()
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.debug("VOD credentials unavailable: %s", exc)
        return {}

    totals: dict[int, dict[str, int]] = defaultdict(lambda: {"vod_bytes": 0})
    file_ids = list(file_org)
    for offset in range(0, len(file_ids), _VOD_BATCH_SIZE):
        batch = file_ids[offset : offset + _VOD_BATCH_SIZE]
        try:
            response = await describe_media_infos(credentials, batch)
        except (*BACKGROUND_INFRA_ERRORS, TencentVodApiError) as exc:
            logger.debug("VOD DescribeMediaInfos failed: %s", exc)
            continue
        for info in parse_media_info_set(response):
            file_id = _file_id_from_media_info(info)
            org_id = file_org.get(file_id or "")
            size = size_bytes_from_media_info(info)
            if org_id is None or size <= 0:
                continue
            totals[org_id]["vod_bytes"] += size
    return dict(totals)
