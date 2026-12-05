"""Seminar disk names stay within the filesystem limit."""

from __future__ import annotations

import errno
from pathlib import Path

from services.features.mindmate_seminar.background_file_preview import preview_cache_path
from services.features.mindmate_seminar.seminar_file_storage import (
    preview_object_key,
    seminar_disk_name,
    seminar_file_failure_reason,
    seminar_preview_basename,
    seminar_preview_name_overflows,
    seminar_preview_failure_marker,
    seminar_preview_scratch_path,
)


def test_short_seminar_names_stay_unchanged(tmp_path: Path) -> None:
    """Existing preview files keep the basename the cache already uses."""
    source = tmp_path / "notes.docx"
    assert seminar_disk_name("notes.docx") == "notes.docx"
    assert preview_cache_path(source) == tmp_path / "notes.docx.preview.pdf"
    assert seminar_preview_failure_marker(source) == tmp_path / "notes.docx.preview.failed"
    preview = preview_cache_path(source)
    assert seminar_preview_scratch_path(preview) == tmp_path / "notes.docx.preview.pdf.tmp"
    assert preview_object_key("2026/11/notes.docx") == "2026/11/notes.docx.preview.pdf"


def test_long_chinese_preview_name_fits_and_can_be_stated(tmp_path: Path) -> None:
    """A lesson-title docx no longer raises ENAMETOOLONG when the preview is checked."""
    stem = "2154f452bad6_" + ("我已经给你上传了课文内容" * 8)
    source = tmp_path / f"{stem}.docx"
    preview = preview_cache_path(source)
    assert len(f"{source.name}.preview.pdf".encode("utf-8")) > 255
    assert len(preview.name.encode("utf-8")) <= 255
    assert preview.name.endswith(".preview.pdf")
    assert preview.name.startswith("2154f452bad6_")
    assert preview.is_file() is False
    assert preview_object_key(f"2026/11/{source.name}") == f"2026/11/{preview.name}"


def test_production_lesson_title_overflows_the_preview_name() -> None:
    """The file the COS sweep keeps naming cannot exist once ``.preview.pdf`` is added."""
    name = (
        "2154f452bad6_我已经给你上传了课文内容和关于这篇课文的教参资料-"
        "请结合课文-教参和最新的初中英语新课标-先为本节课设计三个教学目标-"
        "分别要符合学习理解-应用实践-迁移创新三个.docx"
    )
    assert len(name.encode("utf-8")) <= 255
    assert seminar_preview_name_overflows(name)
    assert not seminar_preview_name_overflows("notes.docx")


def test_failure_reason_names_a_long_path_without_errno_text() -> None:
    """Operators see name_too_long, not Python's [Errno 36] spelling."""
    exc = OSError(errno.ENAMETOOLONG, "File name too long", "lesson.docx.preview.pdf")
    assert seminar_file_failure_reason(exc) == "name_too_long"
    assert "Errno" not in seminar_file_failure_reason(exc)
    assert seminar_file_failure_reason(PermissionError(errno.EACCES, "denied")) == "permission_denied"
    assert seminar_file_failure_reason(ValueError("upload_failed")) == "upload_failed"


def test_preview_basename_matches_the_local_cache_for_an_overlong_key() -> None:
    """COS preview keys use the same shortened basename as the local cache."""
    original = "2154f452bad6_" + ("课" * 120) + ".docx"
    local = seminar_disk_name(original)
    assert len(local.encode("utf-8")) <= 255
    assert seminar_preview_basename(original) == seminar_preview_basename(local)
    assert len(seminar_preview_basename(original).encode("utf-8")) <= 255
