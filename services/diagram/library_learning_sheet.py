"""Validate and name learning-sheet files saved into My library."""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import quote

from models.domain.library_learning_sheets import (
    LEARNING_SHEET_FORMAT_DOCX,
    LEARNING_SHEET_FORMAT_PDF,
)

LearningSheetFormat = Literal["pdf", "docx"]

MAX_LEARNING_SHEET_BYTES = 20 * 1024 * 1024
MAX_LEARNING_SHEETS_PER_USER = 200
MAX_LEARNING_SHEET_TITLE = 200

_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)
_PDF_MAGIC = b"%PDF"
_DOCX_MAGIC = b"PK"
_MIME_BY_FORMAT: dict[LearningSheetFormat, str] = {
    LEARNING_SHEET_FORMAT_PDF: "application/pdf",
    LEARNING_SHEET_FORMAT_DOCX: ("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}


def detect_learning_sheet_format(payload: bytes, filename: str) -> LearningSheetFormat | None:
    """Return pdf or docx when the payload matches that file type."""
    lowered = filename.lower().strip()
    if payload.startswith(_PDF_MAGIC) and (not lowered or lowered.endswith(".pdf") or "." not in lowered):
        return LEARNING_SHEET_FORMAT_PDF
    if payload.startswith(_DOCX_MAGIC) and (not lowered or lowered.endswith(".docx") or "." not in lowered):
        return LEARNING_SHEET_FORMAT_DOCX
    return None


def mime_type_for_format(file_format: LearningSheetFormat) -> str:
    """Return the MIME type stored with a learning-sheet file."""
    return _MIME_BY_FORMAT[file_format]


def sanitize_learning_sheet_filename(name: str, file_format: LearningSheetFormat) -> str:
    """Keep a download filename with the matching extension."""
    stem = name.strip()
    suffix = f".{file_format}"
    if stem.lower().endswith(suffix):
        stem = stem[: -len(suffix)]
    cleaned = _SAFE_NAME.sub("-", stem).strip("-.")[:80]
    return f"{cleaned or 'learning-sheet'}{suffix}"


def sanitize_learning_sheet_title(title: str, filename: str) -> str:
    """Prefer the given title, otherwise the filename stem."""
    cleaned = title.strip() or filename.rsplit(".", 1)[0].strip()
    return (cleaned or "learning-sheet")[:MAX_LEARNING_SHEET_TITLE]


def learning_sheet_content_disposition(filename: str) -> str:
    """HTTP headers are latin-1; use RFC 5987 for non-ASCII titles."""
    ascii_raw = filename.encode("ascii", "ignore").decode("ascii")
    ascii_stem = _SAFE_NAME.sub("-", ascii_raw.rsplit(".", 1)[0]).strip("._- ")
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    ascii_name = f"{ascii_stem or 'learning-sheet'}.{extension}"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
