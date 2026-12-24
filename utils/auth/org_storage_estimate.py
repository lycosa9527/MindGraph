"""
Organization resource-space usage estimates from PostgreSQL, COS, OSS, and VOD.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from utils.auth.org_cos_storage import org_cos_storage_by_org
from utils.auth.org_oss_storage import org_oss_storage_by_org
from utils.auth.org_storage_sql import (
    SQL_FIELDS,
    ColumnBytesFn,
    column_bytes_fn,
    grouped_course_resource_bytes,
    grouped_diagram_bytes,
    grouped_export_bytes,
    grouped_knowledge_attachment_bytes,
    grouped_knowledge_bytes,
    grouped_knowledge_markdown_fallback_bytes,
    grouped_seminar_bytes,
    grouped_shared_diagram_bytes,
    grouped_snapshot_bytes,
    grouped_training_bytes,
    grouped_workshop_bytes,
)
from utils.auth.org_storage_sql_text import (
    grouped_classroom_text_bytes,
    grouped_comment_text_bytes,
    grouped_kitty_text_bytes,
    grouped_knowledge_chunk_bytes,
    grouped_learning_spec_bytes,
    grouped_library_demo_bytes,
    grouped_preview_spec_bytes,
    grouped_seminar_text_bytes,
    grouped_showcase_spec_bytes,
    grouped_vod_text_bytes,
    grouped_workshop_text_bytes,
    grouped_zhihui_text_bytes,
)
from utils.auth.org_vod_storage import org_vod_storage_by_org

_COS_FIELDS = (
    "avatars_bytes",
    "org_avatars_bytes",
    "learning_space_bytes",
    "course_resource_bytes",
    "seminar_cos_bytes",
    "workshop_cos_bytes",
    "training_cos_bytes",
    "showcase_bytes",
    "zhihui_bytes",
    "classroom_bytes",
    "temp_images_bytes",
    "knowledge_markdown_bytes",
)
_REMOTE_FIELDS = (
    "knowledge_oss_bytes",
    "vod_bytes",
)
_MAX_PAIRS = (
    ("seminar_cos_bytes", "seminar_bytes"),
    ("workshop_cos_bytes", "workshop_bytes"),
    ("training_cos_bytes", "training_bytes"),
    ("course_resource_bytes", "course_resource_db_bytes"),
)
_FALLBACK_PAIRS = (("knowledge_markdown_bytes", "knowledge_markdown_fallback_bytes"),)
_PAIR_FIELDS = frozenset(field for pair in (*_MAX_PAIRS, *_FALLBACK_PAIRS) for field in pair)
_COUNTED_FIELDS = tuple(field for field in (*SQL_FIELDS, *_COS_FIELDS, *_REMOTE_FIELDS) if field not in _PAIR_FIELDS)


def empty_storage_breakdown() -> dict[str, int]:
    """Zeroed resource-space breakdown."""
    breakdown = {field: 0 for field in SQL_FIELDS}
    breakdown.update({field: 0 for field in _COS_FIELDS})
    breakdown.update({field: 0 for field in _REMOTE_FIELDS})
    breakdown["total_bytes"] = 0
    return breakdown


def _merge_org_maps(
    sql_maps: dict[str, dict[int, int]],
    remote_maps: dict[int, dict[str, int]],
    org_id: int | None,
) -> dict[int, dict[str, int]]:
    """Combine SQL and remote maps into per-organization breakdowns."""
    org_ids: set[int] = set()
    if org_id is not None:
        org_ids.add(org_id)
    else:
        for mapping in sql_maps.values():
            org_ids.update(mapping)
        org_ids.update(remote_maps)

    merged: dict[int, dict[str, int]] = {}
    for current_id in org_ids:
        breakdown = empty_storage_breakdown()
        for field, mapping in sql_maps.items():
            breakdown[field] = mapping.get(current_id, 0)
        remote_breakdown = remote_maps.get(current_id, {})
        for field in (*_COS_FIELDS, *_REMOTE_FIELDS):
            breakdown[field] = int(remote_breakdown.get(field, 0) or 0)
        pair_bytes = 0
        for preferred, fallback in _MAX_PAIRS:
            chosen = max(breakdown[preferred], breakdown[fallback])
            breakdown[preferred] = chosen
            pair_bytes += chosen
        for preferred, fallback in _FALLBACK_PAIRS:
            chosen = breakdown[preferred]
            if chosen <= 0:
                chosen = breakdown[fallback]
            breakdown[preferred] = chosen
            pair_bytes += chosen
        breakdown["total_bytes"] = sum(breakdown[field] for field in _COUNTED_FIELDS) + pair_bytes
        merged[current_id] = breakdown
    return merged


def _combine_remote_maps(*maps: dict[int, dict[str, int]]) -> dict[int, dict[str, int]]:
    """Merge COS, OSS, and VOD maps keyed by organization."""
    combined: dict[int, dict[str, int]] = {}
    for mapping in maps:
        for org_id, fields in mapping.items():
            bucket = combined.setdefault(org_id, {})
            for field, value in fields.items():
                bucket[field] = bucket.get(field, 0) + int(value or 0)
    return combined


async def _sql_storage_maps(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[str, dict[int, int]]:
    """Collect every PostgreSQL resource-space map."""
    return {
        "diagrams_bytes": await grouped_diagram_bytes(db, col_bytes, org_id),
        "snapshots_bytes": await grouped_snapshot_bytes(db, col_bytes, org_id),
        "shared_diagrams_bytes": await grouped_shared_diagram_bytes(db, col_bytes, org_id),
        "knowledge_bytes": await grouped_knowledge_bytes(db, org_id),
        "knowledge_attachments_bytes": await grouped_knowledge_attachment_bytes(db, org_id),
        "knowledge_markdown_fallback_bytes": await grouped_knowledge_markdown_fallback_bytes(db, org_id),
        "seminar_bytes": await grouped_seminar_bytes(db, org_id),
        "seminar_text_bytes": await grouped_seminar_text_bytes(db, col_bytes, org_id),
        "workshop_bytes": await grouped_workshop_bytes(db, org_id),
        "workshop_text_bytes": await grouped_workshop_text_bytes(db, col_bytes, org_id),
        "training_bytes": await grouped_training_bytes(db, org_id),
        "course_resource_db_bytes": await grouped_course_resource_bytes(db, org_id),
        "knowledge_chunk_bytes": await grouped_knowledge_chunk_bytes(db, col_bytes, org_id),
        "showcase_spec_bytes": await grouped_showcase_spec_bytes(db, col_bytes, org_id),
        "learning_spec_bytes": await grouped_learning_spec_bytes(db, col_bytes, org_id),
        "preview_spec_bytes": await grouped_preview_spec_bytes(db, col_bytes, org_id),
        "library_demo_bytes": await grouped_library_demo_bytes(db, col_bytes, org_id),
        "zhihui_text_bytes": await grouped_zhihui_text_bytes(db, col_bytes, org_id),
        "classroom_text_bytes": await grouped_classroom_text_bytes(db, col_bytes, org_id),
        "kitty_text_bytes": await grouped_kitty_text_bytes(db, col_bytes, org_id),
        "comment_text_bytes": await grouped_comment_text_bytes(db, col_bytes, org_id),
        "vod_text_bytes": await grouped_vod_text_bytes(db, col_bytes, org_id),
        "export_bytes": await grouped_export_bytes(db, org_id),
    }


async def org_resource_storage_by_org(
    db: AsyncSession,
    org_id: int | None = None,
) -> dict[int, dict[str, int]]:
    """Estimate resource-space bytes for one school or every school."""
    conn = await db.connection()
    col_bytes = column_bytes_fn(conn.dialect.name)
    sql_maps = await _sql_storage_maps(db, col_bytes, org_id)
    remote_maps = _combine_remote_maps(
        await org_cos_storage_by_org(db),
        await org_oss_storage_by_org(db),
        await org_vod_storage_by_org(db),
    )
    if org_id is not None:
        remote_maps = {org_id: remote_maps[org_id]} if org_id in remote_maps else {}
    return _merge_org_maps(sql_maps, remote_maps, org_id)


async def org_resource_storage_estimate(db: AsyncSession, org_id: int) -> dict[str, int]:
    """Estimate one school's resource-space usage."""
    by_org = await org_resource_storage_by_org(db, org_id)
    return by_org.get(org_id, empty_storage_breakdown())


async def org_diagram_storage_estimate(db: AsyncSession, org_id: int) -> dict[str, int]:
    """
    Estimate org resource storage.

    Kept as the historical entry point. The total now includes diagrams plus
    later school assets such as documents, seminar files, avatars, and audio.
    """
    return await org_resource_storage_estimate(db, org_id)


async def storage_used_bytes_by_org_ids(
    db: AsyncSession,
    org_ids: list[int],
) -> dict[int, int]:
    """Resource-space used bytes for the given organization ids."""
    if not org_ids:
        return {}
    by_org = await org_resource_storage_by_org(db)
    return {org_id: int(by_org.get(org_id, {}).get("total_bytes", 0) or 0) for org_id in org_ids}


# Re-export helpers used by existing tests.
_column_bytes_fn = column_bytes_fn
