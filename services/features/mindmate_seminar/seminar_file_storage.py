"""MindMate seminar file bytes: private COS, local disk only when COS is off.

Chat text stays in Postgres. ``storage_key`` is a logical key. The browser
always reads bytes through the seminar download route (fetch + blob), so COS
objects are proxied instead of redirected.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import errno
import logging
import shutil
import time
from pathlib import Path
from typing import Optional

from config.settings import config
from services.features.workshop_chat.attachment_storage import (
    assert_safe_logical_key,
    is_legacy_disk_path,
    local_path_for_key,
)
from services.utils.error_types import FILE_IO_ERRORS
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    cos_object_key,
    delete_object,
    get_object_bytes,
    object_exists,
    upload_bytes,
)

logger = logging.getLogger(__name__)

_PREVIEW_SUFFIX = ".preview.pdf"
_PREVIEW_FAIL_SUFFIX = ".preview.failed"
_SCRATCH_TMP_SUFFIX = ".pdf.tmp"
_WORK_DIR_PREFIX = ".preview-work-"
_LOG = "[Seminar/COS]"
_CACHE_MAX_AGE_SECONDS = 86400
_DISK_NAME_MAX_BYTES = 255
_VALUE_REASONS = frozenset(
    {
        "empty_reply",
        "file_limit",
        "file_too_large",
        "file_type",
        "name_too_long",
        "permission_denied",
        "preview_failed",
        "preview_missing",
        "preview_unsupported",
        "reply_too_large",
        "room_not_found",
        "upload_failed",
    }
)


def seminar_disk_name(name: str, *, reserve: int = 0, keep_tail: str = "") -> str:
    """Basename that fits the filesystem name limit, keeping the start and suffix.

    Linux rejects a path segment longer than 255 bytes. A Chinese title counted
    in characters can still overflow that once a preview suffix is added.
    ``keep_tail`` preserves a multi-part ending such as ``.preview.pdf``.
    """
    budget = max(_DISK_NAME_MAX_BYTES - max(reserve, 0), 1)
    encoded = name.encode("utf-8")
    if len(encoded) <= budget:
        return name
    tail = keep_tail or Path(name).suffix
    tail_bytes = tail.encode("utf-8")
    if not tail_bytes or len(tail_bytes) >= budget or not name.endswith(tail):
        tail = ""
        tail_bytes = b""
    head = encoded[: budget - len(tail_bytes)].decode("utf-8", "ignore")
    fitted = f"{head}{tail}"
    while head and len(fitted.encode("utf-8")) > budget:
        head = head[:-1]
        fitted = f"{head}{tail}"
    return fitted or tail or "file"


def seminar_preview_basename(source_name: str) -> str:
    """Preview PDF basename beside ``source_name``, still within the name limit."""
    local = seminar_disk_name(source_name)
    return seminar_disk_name(f"{local}{_PREVIEW_SUFFIX}", keep_tail=_PREVIEW_SUFFIX)


def seminar_preview_name_overflows(name: str) -> bool:
    """True when ``name`` plus ``.preview.pdf`` cannot be a directory entry."""
    return len(f"{name}{_PREVIEW_SUFFIX}".encode("utf-8")) > _DISK_NAME_MAX_BYTES


def seminar_file_failure_reason(exc: BaseException) -> str:
    """Stable reason code for a seminar file failure. Never the raw errno text."""
    if isinstance(exc, FileNotFoundError):
        return "missing"
    if isinstance(exc, PermissionError):
        return "permission_denied"
    if isinstance(exc, OSError):
        if exc.errno == errno.ENAMETOOLONG:
            return "name_too_long"
        symbol = errno.errorcode.get(exc.errno or 0, "")
        if symbol:
            return symbol.lower()
        return "io_error"
    if isinstance(exc, ValueError):
        text = str(exc).strip()
        if text in _VALUE_REASONS:
            return text
        return "invalid"
    return "error"


def _fit_logical_key(logical_key: str) -> str:
    """Shorten only the last segment so the stored key can be written locally."""
    parent, sep, name = logical_key.rpartition("/")
    fitted = seminar_disk_name(name)
    if fitted == name:
        return logical_key
    logger.info("[SeminarFiles] storage basename shortened stored=%s", fitted)
    if sep:
        return f"{parent}/{fitted}"
    return fitted


def cos_seminar_enabled() -> bool:
    """True when seminar COS storage is on and credentials exist."""
    if not config.COS_SEMINAR_ENABLED:
        return False
    return cos_credentials_configured()


def full_seminar_cos_key(logical_key: str) -> str:
    """Bucket key under the mindmate prefix (``{server}/mindmate`` or ``mindmate/mindgraph``)."""
    return cos_object_key(assert_safe_logical_key(logical_key), prefix=config.COS_SEMINAR_PREFIX)


def _cos_logical_key(storage_key: str) -> Optional[str]:
    """Return a COS logical key, or None for legacy disk paths and traversal."""
    if is_legacy_disk_path(storage_key):
        return None
    try:
        return assert_safe_logical_key(storage_key)
    except ValueError:
        return None


def preview_object_key(storage_key: str) -> Optional[str]:
    """COS logical key for a converted Office preview PDF."""
    logical = _cos_logical_key(storage_key)
    if logical is None:
        return None
    parent, sep, name = logical.rpartition("/")
    fitted = seminar_preview_basename(name)
    if sep:
        return f"{parent}/{fitted}"
    return fitted


def put_seminar_bytes_sync(
    logical_key: str,
    data: bytes,
    content_type: str,
    static_root: Path,
) -> str:
    """Write bytes to COS or local disk. Returns the logical key to persist."""
    key = _fit_logical_key(assert_safe_logical_key(logical_key))
    if cos_seminar_enabled():
        uploaded = upload_bytes(
            data,
            full_seminar_cos_key(key),
            max_retries=1,
            log_prefix=_LOG,
            content_type=content_type,
        )
        if not uploaded:
            raise ValueError("upload_failed")
        logger.info("[SeminarFiles] COS put bytes=%s key=%s", len(data), key)
        return key
    path = local_path_for_key(key, static_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(data)
    except OSError as exc:
        reason = seminar_file_failure_reason(exc)
        logger.warning("[SeminarFiles] local put failed key=%s reason=%s", key, reason)
        if reason in {"name_too_long", "permission_denied"}:
            raise ValueError(reason) from exc
        raise ValueError("upload_failed") from exc
    logger.info("[SeminarFiles] local put bytes=%s key=%s", len(data), key)
    return key


def read_seminar_bytes_sync(storage_key: str, *, max_bytes: int) -> Optional[bytes]:
    """Read one complete seminar object from COS.

    None when COS is off, the object is missing, or it is larger than
    ``max_bytes``. A ranged prefix is not the stored file, so MindMate must
    not upload one to Dify. Preview PDFs use ``pull_preview_pdf_sync``.
    """
    logical = _cos_logical_key(storage_key)
    if logical is None or not cos_seminar_enabled():
        return None
    data = get_object_bytes(
        full_seminar_cos_key(logical),
        max_retries=1,
        log_prefix=_LOG,
    )
    if not data:
        return None
    if len(data) > max_bytes:
        logger.warning("%s object larger than cap key=%s bytes=%s", _LOG, logical, len(data))
        return None
    return data


def mirror_local_seminar_file_sync(
    storage_key: str,
    path: Path,
    *,
    content_type: str = "",
) -> bool:
    """Upload a disk-only seminar file to COS. True only when this call stored a new object."""
    logical = _cos_logical_key(storage_key)
    if logical is None or not cos_seminar_enabled() or not path.is_file():
        return False
    full_key = full_seminar_cos_key(logical)
    if object_exists(full_key):
        return False
    uploaded = upload_bytes(
        path.read_bytes(),
        full_key,
        max_retries=1,
        log_prefix=_LOG,
        content_type=content_type or None,
    )
    if uploaded:
        logger.info("[SeminarFiles] COS mirror key=%s", logical)
        return True
    logger.warning("[SeminarFiles] COS mirror failed key=%s", logical)
    return False


def mirror_cached_preview_pdf_sync(storage_key: str, path: Path) -> bool:
    """Upload a local Office preview PDF. Raise when COS is on and the put fails."""
    logical = preview_object_key(storage_key)
    if logical is None or not cos_seminar_enabled() or not path.is_file():
        return False
    full_key = full_seminar_cos_key(logical)
    if object_exists(full_key):
        return False
    uploaded = upload_bytes(
        path.read_bytes(),
        full_key,
        max_retries=1,
        log_prefix=_LOG,
        content_type="application/pdf",
    )
    if not uploaded:
        logger.warning("[SeminarFiles] COS preview mirror failed key=%s", logical)
        raise ValueError("upload_failed")
    logger.info("[SeminarFiles] COS preview mirror key=%s", logical)
    return True


def put_preview_pdf_sync(storage_key: str, data: bytes) -> None:
    """Store a converted preview PDF in COS. Raise when that put fails."""
    logical = preview_object_key(storage_key)
    if logical is None or not data or not cos_seminar_enabled():
        return
    uploaded = upload_bytes(
        data,
        full_seminar_cos_key(logical),
        max_retries=1,
        log_prefix=_LOG,
        content_type="application/pdf",
    )
    if not uploaded:
        logger.warning("[SeminarFiles] COS preview upload failed key=%s", logical)
        raise ValueError("upload_failed")
    logger.info("[SeminarFiles] COS preview put bytes=%s key=%s", len(data), logical)


def pull_preview_pdf_sync(storage_key: str, dest: Path) -> bool:
    """Download a converted preview PDF from COS onto ``dest``.

    A missing preview is a normal cache miss. HEAD it first so the SDK does
    not log the GET 404 body.
    """
    logical = preview_object_key(storage_key)
    if logical is None or not cos_seminar_enabled():
        return False
    full_key = full_seminar_cos_key(logical)
    if not object_exists(full_key):
        logger.debug("%s preview pdf missing key=%s", _LOG, logical)
        return False
    data = get_object_bytes(
        full_key,
        max_retries=1,
        log_prefix=_LOG,
    )
    if not data:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


def _relative_cache_key(static_root: Path, path: Path) -> Optional[str]:
    """Logical key for a file under the seminar static tree."""
    try:
        key = path.resolve().relative_to(static_root.resolve()).as_posix()
    except FILE_IO_ERRORS:
        return None
    if not key or ".." in key.split("/"):
        return None
    return key


def _cos_has_logical_key(logical_key: str) -> bool:
    if not cos_seminar_enabled():
        return False
    return object_exists(full_seminar_cos_key(logical_key))


def _expired(path: Path, now: float, max_age_seconds: int) -> bool:
    try:
        return now - path.stat().st_mtime > max_age_seconds
    except FILE_IO_ERRORS:
        return False


def seminar_preview_work_dir(source: Path) -> Path:
    """LibreOffice scratch directory beside a seminar source file."""
    stem = seminar_disk_name(source.stem, reserve=len(_WORK_DIR_PREFIX.encode("utf-8")))
    return source.parent / f"{_WORK_DIR_PREFIX}{stem}"


def seminar_preview_failure_marker(source: Path) -> Path:
    """Local note that this exact source could not be converted to PDF."""
    return source.with_name(seminar_disk_name(f"{source.name}{_PREVIEW_FAIL_SUFFIX}", keep_tail=_PREVIEW_FAIL_SUFFIX))


def seminar_preview_scratch_path(pdf_path: Path) -> Path:
    """Atomic-replace temp written next to a preview PDF."""
    return pdf_path.with_name(seminar_disk_name(f"{pdf_path.stem}{_SCRATCH_TMP_SUFFIX}", keep_tail=_SCRATCH_TMP_SUFFIX))


def _unlink_seminar_file(path: Path) -> bool:
    """Remove one local file. A name the filesystem rejects is already absent."""
    try:
        if not path.is_file():
            return False
        path.unlink(missing_ok=True)
    except OSError as exc:
        if seminar_file_failure_reason(exc) == "name_too_long":
            return False
        logger.warning(
            "[SeminarFiles] local copy remove failed name=%s reason=%s",
            path.name,
            seminar_file_failure_reason(exc),
        )
        return False
    return True


def discard_overlong_seminar_copy(
    disk: Path,
    *,
    max_age_seconds: int = _CACHE_MAX_AGE_SECONDS,
) -> int:
    """Delete a stale local seminar file that cannot be mirrored.

    Returns how many files were removed. A copy still inside the cache window
    stays, so a preview that is open can finish. Nothing is sent to COS.
    """
    try:
        source_ready = disk.is_file()
    except OSError as exc:
        if seminar_file_failure_reason(exc) != "name_too_long":
            logger.warning(
                "[SeminarFiles] local copy remove failed name=%s reason=%s",
                disk.name,
                seminar_file_failure_reason(exc),
            )
        return 0
    if source_ready and not _expired(disk, time.time(), max_age_seconds):
        return 0
    preview = disk.with_name(seminar_preview_basename(disk.name))
    targets = (
        disk,
        preview,
        seminar_preview_failure_marker(disk),
        seminar_preview_scratch_path(preview),
    )
    removed = 0
    for path in targets:
        if _unlink_seminar_file(path):
            removed += 1
    return removed


def release_seminar_preview_cache_sync(storage_key: str, source: Path, pdf_path: Path) -> None:
    """Drop LibreOffice scratch, and local copies once COS holds the bytes."""
    scratch = seminar_preview_scratch_path(pdf_path)
    if scratch.is_file() and scratch != source:
        scratch.unlink(missing_ok=True)
    work = seminar_preview_work_dir(source)
    if work.is_dir():
        shutil.rmtree(work, ignore_errors=True)
    if not cos_seminar_enabled():
        return
    logical = _cos_logical_key(storage_key)
    preview_key = preview_object_key(storage_key)
    if preview_key and pdf_path != source and pdf_path.is_file() and _cos_has_logical_key(preview_key):
        pdf_path.unlink(missing_ok=True)
    if logical and source.is_file() and _cos_has_logical_key(logical):
        source.unlink(missing_ok=True)


def _overlong_source_name(path: Path) -> bool:
    """True for an uploaded file whose preview sibling cannot be named."""
    if path.name.endswith((_PREVIEW_SUFFIX, _PREVIEW_FAIL_SUFFIX, _SCRATCH_TMP_SUFFIX)):
        return False
    return seminar_preview_name_overflows(path.name)


def cleanup_seminar_disk_cache(
    static_root: Path,
    max_age_seconds: int = _CACHE_MAX_AGE_SECONDS,
) -> int:
    """Remove seminar working copies that COS already holds, plus old preview scratch.

    Preview PDFs, conversion-failure notes, and LibreOffice work dirs are
    regenerable. The uploaded bytes stay on disk when COS is off or the object
    is not in the bucket yet. A stale source whose preview name does not fit
    is deleted instead of uploaded.
    """
    if not static_root.is_dir():
        return 0
    now = time.time()
    removed = 0
    work_dirs: list[Path] = []
    files: list[Path] = []
    try:
        for path in static_root.rglob("*"):
            if path.is_dir() and path.name.startswith(_WORK_DIR_PREFIX):
                work_dirs.append(path)
            elif path.is_file():
                files.append(path)
    except FILE_IO_ERRORS as exc:
        logger.warning("[SeminarFiles] cache scan failed: %s", exc)
        return 0

    for path in work_dirs:
        if not _expired(path, now, max_age_seconds):
            continue
        shutil.rmtree(path, ignore_errors=True)
        removed += 1

    for path in files:
        if not path.is_file():
            continue
        if cos_seminar_enabled() and _overlong_source_name(path):
            removed += discard_overlong_seminar_copy(path, max_age_seconds=max_age_seconds)
            continue
        if not _expired(path, now, max_age_seconds):
            continue
        if path.name.endswith(_SCRATCH_TMP_SUFFIX):
            path.unlink(missing_ok=True)
            removed += 1
            continue
        if path.name.endswith(_PREVIEW_FAIL_SUFFIX):
            path.unlink(missing_ok=True)
            removed += 1
            continue
        if path.name.endswith(_PREVIEW_SUFFIX):
            if cos_seminar_enabled():
                logical = _relative_cache_key(static_root, path)
                if logical is not None and _cos_has_logical_key(logical):
                    path.unlink(missing_ok=True)
                    removed += 1
                continue
            source = path.with_name(path.name[: -len(_PREVIEW_SUFFIX)])
            if source.is_file():
                path.unlink(missing_ok=True)
                removed += 1
            continue
        logical = _relative_cache_key(static_root, path)
        if logical is not None and _cos_has_logical_key(logical):
            path.unlink(missing_ok=True)
            removed += 1

    if removed:
        logger.info("[SeminarFiles] cache cleanup removed %s local file(s)", removed)
    return removed


def delete_seminar_bytes_sync(storage_key: str, static_root: Path) -> None:
    """Remove local bytes, the local preview PDF, and the COS objects."""
    try:
        path = local_path_for_key(storage_key, static_root)
    except ValueError:
        path = None
    if path is not None and path.is_file():
        path.unlink(missing_ok=True)
    if path is not None:
        preview = path.with_name(seminar_preview_basename(path.name))
        if preview.is_file():
            preview.unlink(missing_ok=True)
        marker = seminar_preview_failure_marker(path)
        if marker.is_file():
            marker.unlink(missing_ok=True)
    logical = _cos_logical_key(storage_key)
    if logical is None or not cos_seminar_enabled():
        return
    delete_object(full_seminar_cos_key(logical))
    preview_key = preview_object_key(storage_key)
    if preview_key is not None:
        delete_object(full_seminar_cos_key(preview_key))
