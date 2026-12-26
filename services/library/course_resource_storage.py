"""Store course sites privately; workspace sites use disk only in development.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from collections.abc import Iterable
from pathlib import Path

from config.cos_env_prefix import is_development_environment
from config.settings import config
from services.library.course_resource_pack import (
    MAX_COURSE_FILES,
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


def _workspace_site(prefix: str) -> bool:
    return prefix.partition("/")[2].startswith("workspace/")


def storage_backend(prefix: str) -> str:
    """Keep legacy uploads readable; workspace publications follow deployment policy."""
    if _workspace_site(prefix):
        if is_development_environment():
            return STORAGE_LOCAL
        if not cos_credentials_configured():
            raise RuntimeError("Workspace publication requires private COS")
        return STORAGE_COS
    return STORAGE_COS if cos_course_resource_enabled() else STORAGE_LOCAL


def logical_prefix_for(user_id: int, resource_id: str, *, workspace: bool = False) -> str:
    """Relative prefix for one course site."""
    if workspace:
        return f"{int(user_id)}/workspace/{resource_id}"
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
    """Create a new site or a staging directory; never remove an existing site."""
    root = local_path_for_key(prefix)
    root.mkdir(mode=0o700, parents=True)
    complete = False
    try:
        for relative, data in files.items():
            target = local_path_for_key(f"{prefix}/{relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        complete = True
    finally:
        if not complete:
            shutil.rmtree(root)


def _upload_cos_site(prefix: str, files: dict[str, bytes]) -> None:
    """Publish the entry point last so new assets are available first."""
    for relative in sorted(files, key=lambda path: path == "index.html"):
        key = full_course_cos_key(f"{prefix}/{relative}")
        ok = upload_bytes(
            files[relative],
            key,
            content_type=mime_type_for_course_path(relative),
            acl="private" if _workspace_site(prefix) else None,
            log_prefix="[CourseResource]",
        )
        if not ok:
            raise RuntimeError("Course COS upload failed")


def _remove_cos_keys(keys: Iterable[str]) -> None:
    """Try every object, but never report a partial deletion as success."""
    failures = sum(not delete_object(key) for key in keys)
    if failures:
        raise RuntimeError(f"Failed to delete {failures} course COS objects")


def _discard_new_site(prefix: str, files: dict[str, bytes], backend: str) -> None:
    """A new UUID has no previous files. Roll back even if listing COS is down."""
    try:
        if backend == STORAGE_COS:
            _remove_cos_keys(full_course_cos_key(f"{prefix}/{path}") for path in files)
        else:
            _delete_local_tree(prefix)
    except (RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] save cleanup failed prefix=%s: %s", prefix, exc)


async def store_course_site(prefix: str, files: dict[str, bytes]) -> None:
    """Do not let cancellation race cleanup against a still-running worker thread."""
    backend = storage_backend(prefix)
    write = _upload_cos_site if backend == STORAGE_COS else _write_local_site
    worker = asyncio.create_task(asyncio.to_thread(write, prefix, files))
    try:
        await asyncio.shield(worker)
    except asyncio.CancelledError:
        try:
            await worker
        except (RuntimeError, ValueError, OSError):
            if backend == STORAGE_COS:
                await asyncio.to_thread(_discard_new_site, prefix, files, backend)
        else:
            await asyncio.to_thread(_discard_new_site, prefix, files, backend)
        raise
    except (RuntimeError, ValueError, OSError):
        if backend == STORAGE_COS:
            await asyncio.to_thread(_discard_new_site, prefix, files, backend)
        raise


def _replace_local_site(prefix: str, files: dict[str, bytes]) -> None:
    """Recover an interrupted swap before staging; retain the last good copy."""
    staging = f"{prefix}.replacing"
    dest = local_path_for_key(prefix)
    staged = local_path_for_key(staging)
    previous = local_path_for_key(f"{prefix}.previous")
    if previous.exists():
        if dest.exists():
            shutil.rmtree(previous)
        else:
            previous.rename(dest)
    _delete_local_tree(staging)
    _write_local_site(staging, files)
    try:
        if dest.exists():
            dest.rename(previous)
        staged.rename(dest)
    finally:
        if previous.exists() and not dest.exists():
            previous.rename(dest)
        _delete_local_tree(staging)
    if previous.exists():
        shutil.rmtree(previous)


def _cos_site_paths(prefix: str) -> set[str]:
    """List an exact directory completely before starting a destructive operation."""
    base = full_course_cos_key(prefix).rstrip("/") + "/"
    try:
        objects = list_prefix(base, raise_on_error=True)
    except OSError as exc:
        raise RuntimeError("Course COS listing failed") from exc
    return {obj["key"].removeprefix(base) for obj in objects if obj["key"].startswith(base)}


def _replace_cos_site(prefix: str, files: dict[str, bytes]) -> None:
    """Single HTML is one atomic PUT. For a bundle keep a bounded rollback in memory."""
    existing = _cos_site_paths(prefix)
    if len(existing | files.keys()) == 1:
        _upload_cos_site(prefix, files)
        return
    if len(existing) > MAX_COURSE_FILES:
        raise RuntimeError("Unexpected course COS inventory")
    previous: dict[str, bytes] = {}
    remaining = MAX_COURSE_UNPACKED_BYTES
    for path in existing:
        data = _read_cos_file(f"{prefix}/{path}", remaining)
        if data is None:
            raise RuntimeError("Cannot snapshot course COS site")
        previous[path] = data
        remaining -= len(data)
    try:
        _upload_cos_site(prefix, files)
        _remove_cos_keys(full_course_cos_key(f"{prefix}/{name}") for name in existing - files.keys())
    except (RuntimeError, ValueError, OSError):
        try:
            _upload_cos_site(prefix, previous)
        finally:
            _remove_cos_keys(full_course_cos_key(f"{prefix}/{name}") for name in files.keys() - existing)
        raise


async def replace_course_site(prefix: str, files: dict[str, bytes]) -> None:
    """Replace a stored course site without deleting the live files first."""
    if storage_backend(prefix) == STORAGE_COS:
        await asyncio.to_thread(_replace_cos_site, prefix, files)
        return
    await asyncio.to_thread(_replace_local_site, prefix, files)


def _delete_cos_site(prefix: str) -> None:
    """Delete every COS object under one course prefix."""
    paths = _cos_site_paths(prefix)
    _remove_cos_keys(full_course_cos_key(f"{prefix}/{path}") for path in paths)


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
    if storage_backend(prefix) == STORAGE_COS:
        await asyncio.to_thread(_delete_cos_site, prefix)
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


def _read_cos_file(logical_key: str, limit: int = MAX_COURSE_UNPACKED_BYTES) -> bytes | None:
    """Read one COS course file without loading more than the unpack budget."""
    try:
        data = get_object_bytes(
            full_course_cos_key(logical_key),
            max_bytes=limit + 1,
            log_prefix="[CourseResource]",
            raise_on_error=True,
        )
    except OSError as exc:
        raise RuntimeError("Course COS read failed") from exc
    if data is None or len(data) > limit:
        return None
    return data


async def read_course_file(prefix: str, relative_path: str) -> bytes | None:
    """Return one stored course file, or None when it is missing."""
    logical = f"{prefix}/{relative_path}".replace("\\", "/")
    if storage_backend(prefix) == STORAGE_COS:
        return await asyncio.to_thread(_read_cos_file, logical)
    return await asyncio.to_thread(_read_local_file, logical)
