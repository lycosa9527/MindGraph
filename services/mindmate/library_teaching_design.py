"""Validate and name teaching-design files saved into My library."""

from __future__ import annotations

import re
from urllib.parse import quote

MAX_TEACHING_DESIGN_BYTES = 20 * 1024 * 1024
MAX_TEACHING_DESIGNS_PER_USER = 200
MAX_TEACHING_DESIGN_TITLE = 200
MAX_TEACHING_DESIGN_SOURCE_ID = 80
TEACHING_DESIGN_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)
_DOCX_MAGIC = b"PK"


def is_teaching_design_docx(payload: bytes) -> bool:
    """Return True when the payload looks like a DOCX zip."""
    return payload.startswith(_DOCX_MAGIC)


def sanitize_teaching_design_filename(name: str) -> str:
    """Keep a download filename with a .docx extension."""
    stem = name.strip()
    if stem.lower().endswith(".docx"):
        stem = stem[:-5]
    cleaned = _SAFE_NAME.sub("-", stem).strip("-.")[:80]
    return f"{cleaned or 'teaching-design'}.docx"


def sanitize_teaching_design_title(title: str, filename: str) -> str:
    """Prefer the given title, otherwise the filename stem."""
    cleaned = title.strip() or filename.rsplit(".", 1)[0].strip()
    return (cleaned or "teaching-design")[:MAX_TEACHING_DESIGN_TITLE]


def sanitize_teaching_design_source_id(value: str | None) -> str | None:
    """Keep a short conversation or message id, or None when empty."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    return cleaned[:MAX_TEACHING_DESIGN_SOURCE_ID]


def teaching_design_content_disposition(filename: str) -> str:
    """HTTP headers are latin-1; use RFC 5987 for non-ASCII titles."""
    ascii_raw = filename.encode("ascii", "ignore").decode("ascii")
    ascii_stem = _SAFE_NAME.sub("-", ascii_raw.rsplit(".", 1)[0]).strip("._- ")
    ascii_name = f"{ascii_stem or 'teaching-design'}.docx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
