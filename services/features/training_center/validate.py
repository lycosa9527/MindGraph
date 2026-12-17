"""Bounds for course titles, chapters, and the certificate wording."""

from __future__ import annotations

from services.features.training_center.errors import TrainingCenterError

_TITLE = 200
_SUMMARY = 2000
_CHAPTER = 80
_CERT = 80
MAX_CHAPTERS = 40
MAX_DURATION_MS = 8 * 60 * 60 * 1000


def clean_title(raw: str) -> str:
    """A non-empty title within the column width."""
    text = raw.strip()
    if not text or len(text) > _TITLE:
        raise TrainingCenterError("bad_title")
    return text


def clean_summary(raw: str) -> str:
    """Optional course blurb."""
    text = raw.strip()
    if len(text) > _SUMMARY:
        raise TrainingCenterError("bad_summary")
    return text


def clean_status(raw: str) -> str:
    """Draft or published."""
    text = raw.strip()
    if text not in {"draft", "published"}:
        raise TrainingCenterError("bad_status")
    return text


def clean_watch_percent(raw: int) -> int:
    """Share of each lesson that must be credited before the certificate."""
    if raw < 50 or raw > 100:
        raise TrainingCenterError("bad_percent")
    return raw


def clean_label(raw: str) -> str:
    """Certificate title or issuer line."""
    text = raw.strip()
    if not text or len(text) > _CERT:
        raise TrainingCenterError("bad_label")
    return text


def clean_duration_ms(raw: int) -> int:
    """Author-supplied length. Zero means copy it from the cloud video when that row has one."""
    if raw < 0 or raw > MAX_DURATION_MS:
        raise TrainingCenterError("bad_duration")
    return raw


def clean_chapters(rows: list[dict[str, object]]) -> list[tuple[str, int]]:
    """Chapter title and start, in the order given."""
    if len(rows) > MAX_CHAPTERS:
        raise TrainingCenterError("bad_chapters")
    cleaned: list[tuple[str, int]] = []
    for row in rows:
        raw_title = row.get("title")
        title = raw_title.strip() if isinstance(raw_title, str) else ""
        start = row.get("start_ms", 0)
        if not title or len(title) > _CHAPTER or not isinstance(start, int) or isinstance(start, bool):
            raise TrainingCenterError("bad_chapters")
        if start < 0 or start > MAX_DURATION_MS:
            raise TrainingCenterError("bad_chapters")
        cleaned.append((title, start))
    return cleaned
