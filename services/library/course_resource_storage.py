"""Store unpacked course-site files on COS, or local disk when COS is off.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from pathlib import Path

from config.settings import config
from services.library.course_resource_pack import (
    MAX_COURSE_UNPACKED_BYTES,
    mime_type_for_course_path,
)
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    cos_object_key,
    delete_object,
    get_object_bytes,
    list_prefix,
    upload_bytes,
)

logger = logging.getLogger(__name__)

STORAGE_COS = "cos"
STORAGE_LOCAL = "local"


def cos_course_resource_enabled() -> bool:
    """True when course-resource COS storage is on and credentials exist."""
    if not config.COS_COURSE_RESOURCE_ENABLED:
        return False
    return cos_credentials_configured()


def storage_backend() -> str:
    """Active byte store: cos | local."""
    return STORAGE_COS if cos_course_resource_enabled() else STORAGE_LOCAL


def logical_prefix_for(user_id: int, resource_id: str) -> str:
    """Relative prefix for one course site."""
    return f"{int(user_id)}/{resource_id}"


def full_course_cos_key(logical_key: str) -> str:
    """Bucket key under COS_COURSE_RESOURCE_PREFIX."""
    cleaned = logical_key.strip().lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        raise ValueError("Invalid course key")
    return cos_object_key(cleaned, prefix=config.COS_COURSE_RESOURCE_PREFIX)


def local_root() -> Path:
    """Local fallback root when COS is off."""
    return Path("static") / "course_resources"


def local_path_for_key(logical_key: str) -> Path:
    """Map a logical key onto the local fallback tree."""
    cleaned = logical_key.strip().lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        raise ValueError("Invalid course key")
    candidate = (local_root() / cleaned).resolve()
    root = local_root().resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Invalid course key")
    return candidate


def _write_local_site(prefix: str, files: dict[str, bytes]) -> None:
    """Replace the local folder for one course site."""
    root = local_path_for_key(prefix)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    for relative, data in files.items():
        target = local_path_for_key(f"{prefix}/{relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _upload_cos_site(prefix: str, files: dict[str, bytes]) -> None:
    """Write every unpacked file to COS."""
    for relative, data in files.items():
        key = full_course_cos_key(f"{prefix}/{relative}")
        ok = upload_bytes(
            data,
            key,
            content_type=mime_type_for_course_path(relative),
            log_prefix="[CourseResource]",
        )
        if not ok:
            raise RuntimeError("Course COS upload failed")


async def store_course_site(prefix: str, files: dict[str, bytes]) -> None:
    """Persist an unpacked course site."""
    try:
        if storage_backend() == STORAGE_COS:
            await asyncio.to_thread(_upload_cos_site, prefix, files)
            return
        await asyncio.to_thread(_write_local_site, prefix, files)
    except (RuntimeError, ValueError, OSError):
        try:
            await delete_course_site(prefix)
        except (RuntimeError, ValueError, OSError) as cleanup_exc:
            logger.error(
                "[CourseResource] partial store cleanup failed prefix=%s: %s",
                prefix,
                cleanup_exc,
            )
        raise


def _replace_local_site(prefix: str, files: dict[str, bytes]) -> None:
    """Write a replacement tree, then swap it into place."""
    staging = f"{prefix}.replacing"
    backup = f"{prefix}.previous"
    _write_local_site(staging, files)
    dest = local_path_for_key(prefix)
    staged = local_path_for_key(staging)
    previous = local_path_for_key(backup)
    if previous.exists():
        shutil.rmtree(previous)
    if dest.exists():
        dest.rename(previous)
    try:
        staged.rename(dest)
    except OSError:
        if previous.exists() and not dest.exists():
            previous.rename(dest)
        raise
    if previous.exists():
        shutil.rmtree(previous)
    if staged.exists():
        shutil.rmtree(staged)


def _cos_site_prefix(prefix: str) -> str:
    """COS list prefix for one course site, with a trailing slash."""
    return full_course_cos_key(prefix).rstrip("/") + "/"


def _replace_cos_site(prefix: str, files: dict[str, bytes]) -> None:
    """Upload the new site, then delete objects that are no longer part of it."""
    existing = [str(item.get("key") or "") for item in list_prefix(_cos_site_prefix(prefix))]
    _upload_cos_site(prefix, files)
    keep = {full_course_cos_key(f"{prefix}/{relative}") for relative in files}
    for key in existing:
        if key and key not in keep:
            delete_object(key)


async def replace_course_site(prefix: str, files: dict[str, bytes]) -> None:
    """Replace a stored course site without deleting the live files first."""
    if storage_backend() == STORAGE_COS:
        await asyncio.to_thread(_replace_cos_site, prefix, files)
        return
    await asyncio.to_thread(_replace_local_site, prefix, files)


def _delete_cos_site(prefix: str) -> None:
    """Delete every COS object under one course prefix."""
    for item in list_prefix(_cos_site_prefix(prefix)):
        key = str(item.get("key") or "")
        if key:
            delete_object(key)


def _delete_local_tree(prefix: str) -> None:
    """Delete one local course folder when it exists."""
    root = local_path_for_key(prefix)
    if root.exists():
        shutil.rmtree(root)


def _delete_local_site(prefix: str) -> None:
    """Delete the local folder for one course site, including replace leftovers."""
    _delete_local_tree(prefix)
    _delete_local_tree(f"{prefix}.replacing")
    _delete_local_tree(f"{prefix}.previous")


async def delete_course_site(prefix: str) -> None:
    """Remove stored files for one course site."""
    if storage_backend() == STORAGE_COS:
        await asyncio.to_thread(_delete_cos_site, prefix)
        return
    if os.getenv("PYTEST_CURRENT_TEST") and not local_root().exists():
        return
    await asyncio.to_thread(_delete_local_site, prefix)


def _read_local_file(logical_key: str) -> bytes | None:
    """Read one local course file."""
    path = local_path_for_key(logical_key)
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_COURSE_UNPACKED_BYTES:
        return None
    return path.read_bytes()


def _read_cos_file(logical_key: str) -> bytes | None:
    """Read one COS course file without loading more than the unpack budget."""
    data = get_object_bytes(
        full_course_cos_key(logical_key),
        max_bytes=MAX_COURSE_UNPACKED_BYTES + 1,
        log_prefix="[CourseResource]",
    )
    if data is None or len(data) > MAX_COURSE_UNPACKED_BYTES:
        return None
    return data


async def read_course_file(prefix: str, relative_path: str) -> bytes | None:
    """Return one stored course file, or None when it is missing."""
    logical = f"{prefix}/{relative_path}".replace("\\", "/")
    if storage_backend() == STORAGE_COS:
        return await asyncio.to_thread(_read_cos_file, logical)
    return await asyncio.to_thread(_read_local_file, logical)
