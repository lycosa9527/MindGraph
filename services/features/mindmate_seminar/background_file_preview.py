"""On-demand PDF preview for seminar shared files (LibreOffice for Office).

Native PDF is served as-is. Office documents are converted once. A file that
LibreOffice rejects is remembered until disk cleanup or until a preview PDF
is stored, so the next open uses extracted text without launching soffice
again. When COS is on, the source and the preview PDF stay in the bucket,
and local working copies are removed after the response bytes are in memory.

When LibreOffice is missing, OOXML files fall back to extracted text so the
room can still open Word / PowerPoint / Excel.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile
from services.features.mindmate_seminar.background_files import (
    MAX_BACKGROUND_BYTES,
    seminar_disk_path,
)
from services.features.mindmate_seminar.office_text_preview import office_text_preview
from services.features.mindmate_seminar.seminar_file_storage import (
    mirror_cached_preview_pdf_sync,
    mirror_local_seminar_file_sync,
    pull_preview_pdf_sync,
    put_preview_pdf_sync,
    read_seminar_bytes_sync,
    release_seminar_preview_cache_sync,
    seminar_file_failure_reason,
    seminar_preview_basename,
    seminar_preview_failure_marker,
    seminar_preview_scratch_path,
    seminar_preview_work_dir,
)
from services.showcase.covers.office_to_pdf import (
    OfficePdfConversionError,
    convert_office_to_pdf,
    office_suffix_needs_pdf,
)
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_PDF_MEDIA = "application/pdf"
_TEXT_MEDIA = "text/plain; charset=utf-8"


@dataclass(frozen=True)
class SeminarFilePreview:
    """Bytes the browser can render: PDF when converted, otherwise extracted text."""

    body: bytes
    media_type: str
    filename: str


def preview_cache_path(source: Path) -> Path:
    """Stable PDF cache path beside the uploaded bytes."""
    return source.with_name(seminar_preview_basename(source.name))


def _materialize_source(storage_key: str) -> Path:
    """Return a local source file, downloading it from COS when this host has no copy."""
    source = seminar_disk_path(storage_key)
    if source is None:
        raise ValueError("preview_missing")
    try:
        ready = source.is_file()
    except OSError as exc:
        reason = seminar_file_failure_reason(exc)
        logger.warning("[SeminarFiles] preview source unreadable key=%s reason=%s", storage_key, reason)
        if reason in {"name_too_long", "permission_denied"}:
            raise ValueError(reason) from exc
        raise ValueError("preview_failed") from exc
    if ready:
        mirror_local_seminar_file_sync(storage_key, source)
        return source
    data = read_seminar_bytes_sync(storage_key, max_bytes=MAX_BACKGROUND_BYTES)
    if not data:
        raise ValueError("preview_missing")
    source.parent.mkdir(parents=True, exist_ok=True)
    try:
        source.write_bytes(data)
    except OSError as exc:
        reason = seminar_file_failure_reason(exc)
        logger.warning("[SeminarFiles] preview cache write failed key=%s reason=%s", storage_key, reason)
        if reason in {"name_too_long", "permission_denied"}:
            raise ValueError(reason) from exc
        raise ValueError("preview_failed") from exc
    return source


def _store_preview_pdf(storage_key: str, cached: Path) -> None:
    """Best-effort COS copy of a converted PDF. The local file is still served."""
    try:
        put_preview_pdf_sync(storage_key, cached.read_bytes())
    except (OSError, ValueError) as exc:
        logger.warning(
            "[SeminarFiles] preview COS put failed key=%s reason=%s",
            storage_key,
            seminar_file_failure_reason(exc),
        )


def _source_digest(source: Path) -> str:
    """Content hash used to tell a new upload from a file that already failed."""
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _forget_preview_failure(source: Path) -> None:
    """Drop a rejection note once a PDF exists for this source."""
    seminar_preview_failure_marker(source).unlink(missing_ok=True)


def _preview_failure_cached(source: Path) -> bool:
    """True when this exact source already failed PDF conversion."""
    marker = seminar_preview_failure_marker(source)
    if not marker.is_file():
        return False
    try:
        recorded = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return False
    if recorded != _source_digest(source):
        marker.unlink(missing_ok=True)
        return False
    return True


def _remember_rejected_document(source: Path, exc: BaseException) -> None:
    """Remember a file soffice itself rejected. Transient faults stay retryable."""
    if not isinstance(exc, OfficePdfConversionError):
        return
    if exc.document_rejected:
        _remember_preview_failure(source)


def _remember_preview_failure(source: Path) -> None:
    """Remember a document-level conversion failure until disk cleanup."""
    marker = seminar_preview_failure_marker(source)
    try:
        marker.write_text(_source_digest(source), encoding="utf-8")
    except OSError as exc:
        logger.debug(
            "[SeminarFiles] preview failure marker skipped file=%s reason=%s",
            source.name,
            seminar_file_failure_reason(exc),
        )


def _convert_preview_pdf(source: Path, filename: str, cached: Path, suffix: str) -> None:
    """Run LibreOffice once and replace ``cached`` with the produced PDF."""
    work = seminar_preview_work_dir(source)
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    tmp = seminar_preview_scratch_path(cached)
    try:
        # LibreOffice keeps the stem; use a copy so odd unicode names stay stable.
        work_source = work / f"source{suffix}"
        shutil.copy2(source, work_source)
        produced = convert_office_to_pdf(work_source, work)
        tmp.write_bytes(produced.read_bytes())
        tmp.replace(cached)
    except (OSError, RuntimeError, ValueError) as exc:
        tmp.unlink(missing_ok=True)
        _remember_rejected_document(source, exc)
        if isinstance(exc, OSError):
            logger.warning(
                "[SeminarFiles] preview convert failed file=%s reason=%s",
                filename,
                seminar_file_failure_reason(exc),
            )
        else:
            logger.warning(
                "[SeminarFiles] preview convert failed file=%s reason=convert_failed detail=%s",
                filename,
                exc,
            )
        raise ValueError("preview_failed") from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _adopt_stored_preview(storage_key: str, source: Path, cached: Path) -> bool:
    """Use a preview PDF already stored in COS and drop any rejection note."""
    if not pull_preview_pdf_sync(storage_key, cached) or not cached.is_file():
        return False
    _forget_preview_failure(source)
    return True


def _ensure_preview_pdf_sync(source: Path, filename: str, storage_key: str) -> Path:
    """Return a readable PDF for ``source``, converting Office when needed."""
    suffix = Path(filename).suffix.lower() or source.suffix.lower()
    if suffix == ".pdf":
        if not source.is_file():
            raise ValueError("preview_missing")
        return source
    if not office_suffix_needs_pdf(suffix):
        raise ValueError("preview_unsupported")
    if not source.is_file():
        raise ValueError("preview_missing")
    cached = preview_cache_path(source)
    if cached.is_file() and cached.stat().st_mtime >= source.stat().st_mtime:
        _forget_preview_failure(source)
        mirror_cached_preview_pdf_sync(storage_key, cached)
        return cached
    if _preview_failure_cached(source):
        if _adopt_stored_preview(storage_key, source, cached):
            return cached
        logger.debug("[SeminarFiles] preview convert skipped; prior failure file=%s", filename)
        raise ValueError("preview_failed")
    if _adopt_stored_preview(storage_key, source, cached):
        return cached
    _convert_preview_pdf(source, filename, cached, suffix)
    _forget_preview_failure(source)
    logger.info("[SeminarFiles] preview_ready file=%s pdf=%s", filename, cached.name)
    _store_preview_pdf(storage_key, cached)
    return cached


def _text_fallback(source: Path, filename: str) -> SeminarFilePreview | None:
    """Extracted Office text when PDF conversion is unavailable."""
    text = office_text_preview(source, filename)
    if not text:
        return None
    logger.info("[SeminarFiles] preview_text_fallback file=%s chars=%s", filename, len(text))
    return SeminarFilePreview(
        body=text.encode("utf-8"),
        media_type=_TEXT_MEDIA,
        filename=f"{Path(filename).stem}.txt",
    )


def _load_preview_bytes_sync(storage_key: str, filename: str) -> SeminarFilePreview:
    """Convert if needed, read the PDF, then drop scratch even when convert fails."""
    source = _materialize_source(storage_key)
    pdf_path = preview_cache_path(source)
    try:
        pdf_path = _ensure_preview_pdf_sync(source, filename, storage_key)
        return SeminarFilePreview(
            body=pdf_path.read_bytes(),
            media_type=_PDF_MEDIA,
            filename=f"{Path(filename).stem}.pdf",
        )
    except ValueError as exc:
        detail = str(exc)
        if detail in {
            "preview_missing",
            "preview_unsupported",
            "room_not_found",
            "name_too_long",
            "permission_denied",
        }:
            raise
        fallback = _text_fallback(source, filename)
        if fallback is not None:
            return fallback
        raise ValueError("preview_failed") from exc
    finally:
        release_seminar_preview_cache_sync(storage_key, source, pdf_path)


async def resolve_background_preview_pdf(session_id: str, file_id: str) -> SeminarFilePreview:
    """Return PDF bytes, or extracted text when LibreOffice cannot convert."""
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, file_id)
        if row is None or row.session_id != session_id:
            raise ValueError("room_not_found")
        storage_key = row.storage_key
        filename = row.filename
    return await asyncio.to_thread(_load_preview_bytes_sync, storage_key, filename)
