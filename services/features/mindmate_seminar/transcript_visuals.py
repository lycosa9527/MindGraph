"""Diagrams and document links from the full seminar transcript.

A member who joins later only receives the latest message page. The artifact
pane used to scrape that page, so earlier diagrams disappeared for every
account except the one that had stayed in the room. This scan reads the
stored transcript so every seat lists the same 产物.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import unquote, urlparse

from sqlalchemy import or_, select

from models.domain.mindmate_seminar import MindmateSeminarMessage
from services.diagram.assistant_markdown import parse_assistant_diagram_library_id
from services.utils.error_types import DATABASE_ERRORS
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_MAX_MATCHING_MESSAGES = 500
# Office links, plus markdown/text names only when they sit at the end of a link.
# A bare "%.txt%" would also match ordinary sentences and crowd diagrams out of the cap.
_VISUAL_MARKERS = (
    "%mg-diagram-id:%",
    "%![mg:%",
    "%mgdid=%",
    "%/temp_images/%",
    "%.pdf%",
    "%.doc%",
    "%.ppt%",
    "%.xls%",
    "%.md)%",
    "%.md?%",
    "%.md %",
    "%.md\n%",
    "%.md\r%",
    "%.md",
    "%.txt)%",
    "%.txt?%",
    "%.txt %",
    "%.txt\n%",
    "%.txt\r%",
    "%.txt",
)
_LIBRARY_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_MARKDOWN_IMAGE_RE = re.compile(r"!\[([^\]]*)]\(([^)\s]+)\)", re.IGNORECASE)
_TEMP_PREVIEW_RE = re.compile(
    r"/temp_images/((?:dingtalk_([a-f0-9]{8})_\d+|diagram_[a-f0-9]{32})\.png)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_DOC_LINK_RE = re.compile(
    r"\[([^\]]+)\]\(([^)\s]+)\)"
    r"|(https?://[^\s<>\"']+\.(?:pdf|docx?|pptx?|xlsx?|md|txt)(?:\?[^\s<>\"']*)?)",
    re.IGNORECASE,
)
_DOC_EXT_RE = re.compile(r"\.(?:pdf|docx?|pptx?|xlsx?|md|txt)(?:$|\?)", re.IGNORECASE)


def diagrams_from_messages(rows: list[tuple[int, str]]) -> list[dict[str, object]]:
    """Canvas shares and temp-image previews, first occurrence wins."""
    seen: set[str] = set()
    found: list[dict[str, object]] = []
    for message_id, content in rows:
        found.extend(_diagrams_in_message(int(message_id), content or "", seen))
    return found


def documents_from_messages(rows: list[tuple[int, str]]) -> list[dict[str, object]]:
    """Markdown and bare document links, first URL wins."""
    seen: set[str] = set()
    found: list[dict[str, object]] = []
    for message_id, content in rows:
        found.extend(_documents_in_message(int(message_id), content or "", seen))
    return found


async def list_transcript_visuals(session_id: str) -> dict[str, list[dict[str, object]]]:
    """Diagrams and document links for one seminar, independent of the live page."""
    rows = await _visual_messages(session_id)
    return {
        "diagrams": diagrams_from_messages(rows),
        "documents": documents_from_messages(rows),
    }


def _diagram_payload(
    preview_id: str,
    label: str,
    message_id: int,
    image_path: str,
    diagram_id: Optional[str],
) -> dict[str, object]:
    return {
        "preview_id": preview_id,
        "label": label,
        "message_id": message_id,
        "image_path": image_path,
        "diagram_id": diagram_id,
    }


def _preview_id(named: re.Match[str], diagram_id: Optional[str]) -> str:
    digest = (named.group(2) or "").lower()
    if digest:
        return digest
    if diagram_id:
        return diagram_id
    filename = (named.group(1) or "").lower()
    return filename[:-4]


def _remember(seen: set[str], *keys: str) -> bool:
    fresh = [key for key in keys if key]
    if not fresh or any(key in seen for key in fresh):
        return False
    seen.update(fresh)
    return True


def _temp_preview_diagrams(
    message_id: int,
    source: str,
    diagram_id: Optional[str],
    seen: set[str],
) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for match in _MARKDOWN_IMAGE_RE.finditer(source):
        url = match.group(2) or ""
        named = _TEMP_PREVIEW_RE.search(url)
        if named is None:
            continue
        preview_id = _preview_id(named, diagram_id)
        keys = (preview_id, diagram_id or "")
        if not _remember(seen, *keys):
            continue
        label = _visible_label(match.group(1) or "", diagram_id)
        found.append(_diagram_payload(preview_id, label, message_id, url, diagram_id))
    return found


def _library_diagram_id(source: str) -> Optional[str]:
    """Library uuid from the comment, ``![mg:uuid]``, or ``mgdid=``."""
    raw = parse_assistant_diagram_library_id(source)
    if not raw:
        return None
    cleaned = raw.strip().lower()
    if _LIBRARY_ID_RE.fullmatch(cleaned):
        return cleaned
    return None


def _visible_label(raw: str, diagram_id: Optional[str]) -> str:
    label = (raw or "").strip()
    if diagram_id and label.lower() == f"mg:{diagram_id}":
        return ""
    return label


def _diagrams_in_message(
    message_id: int,
    source: str,
    seen: set[str],
) -> list[dict[str, object]]:
    diagram_id = _library_diagram_id(source)
    found = _temp_preview_diagrams(message_id, source, diagram_id, seen)
    if found or not diagram_id or diagram_id in seen:
        return found
    seen.add(diagram_id)
    image = _MARKDOWN_IMAGE_RE.search(source)
    label = ""
    path = ""
    if image is not None:
        label = _visible_label(image.group(1) or "", diagram_id)
        path = image.group(2) or ""
    found.append(_diagram_payload(diagram_id, label, message_id, path, diagram_id))
    return found


def _diagram_keys(row: dict[str, object]) -> list[str]:
    found: list[str] = []
    for field in ("diagram_id", "preview_id"):
        value = str(row.get(field) or "").strip().lower()
        if value and value not in found:
            found.append(value)
    return found


def _label_is_placeholder(value: object) -> bool:
    text = str(value or "").strip().lower()
    return not text or text.startswith("mg:")


def merge_diagram_visuals(
    transcript: list[dict[str, object]],
    shelved: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Chat previews first. A shelf row fills a diagram the transcript did not name."""
    order: list[dict[str, object]] = []
    by_key: dict[str, dict[str, object]] = {}
    for row in [*transcript, *shelved]:
        row_keys = _diagram_keys(row)
        current = next((by_key[key] for key in row_keys if key in by_key), None)
        if current is None:
            copied = dict(row)
            order.append(copied)
            for key in row_keys:
                by_key[key] = copied
            continue
        if not str(current.get("image_path") or "") and row.get("image_path"):
            current["image_path"] = row["image_path"]
        if _label_is_placeholder(current.get("label")) and not _label_is_placeholder(row.get("label")):
            current["label"] = row["label"]
        if not str(current.get("diagram_id") or "") and row.get("diagram_id"):
            current["diagram_id"] = row["diagram_id"]
            for key in _diagram_keys(current):
                by_key[key] = current
    return order


def _basename_from_url(url: str) -> str:
    path = urlparse(url).path or url
    base = path.rstrip("/").rsplit("/", 1)[-1] or url
    return unquote(base)


def _documents_in_message(
    message_id: int,
    source: str,
    seen: set[str],
) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for match in _DOC_LINK_RE.finditer(source):
        label = (match.group(1) or "").strip()
        linked = (match.group(2) or match.group(3) or "").strip()
        if not linked or not _DOC_EXT_RE.search(linked):
            continue
        key = linked.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append(
            {
                "id": key,
                "title": label or _basename_from_url(linked),
                "url": linked,
                "message_id": message_id,
            }
        )
    return found


async def _visual_messages(session_id: str) -> list[tuple[int, str]]:
    # Oldest matches first. The open room already holds the newest page, so the
    # cap has to keep the earlier diagrams that page never loaded.
    marker = or_(*(MindmateSeminarMessage.content.like(pattern) for pattern in _VISUAL_MARKERS))
    try:
        async with system_rls_session() as db:
            result = await db.execute(
                select(MindmateSeminarMessage.id, MindmateSeminarMessage.content)
                .where(MindmateSeminarMessage.session_id == session_id, marker)
                .order_by(MindmateSeminarMessage.id.asc())
                .limit(_MAX_MATCHING_MESSAGES)
            )
            return [(int(row.id), str(row.content or "")) for row in result.all()]
    except DATABASE_ERRORS as exc:
        logger.warning("[SeminarArtifacts] transcript scan failed session=%s: %s", session_id, exc)
        return []
