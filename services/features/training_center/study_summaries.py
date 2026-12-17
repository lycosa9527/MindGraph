"""Optional lesson summaries, published separately from the course catalog and media."""

import json
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from services.features.training_center.course_storage import course_prefix, media_course_id
from services.features.training_center.transcript import Transcript
from services.utils.tencent_cos_client import get_object_bytes, head_object

SUMMARIES_FILE = "lesson-summaries.json"
MAX_SUMMARIES_BYTES = 256 * 1024


class LessonSummary(BaseModel):
    """A short, reviewed paragraph for one specific transcript revision."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    summary: str = Field(min_length=1, max_length=400)


@lru_cache(maxsize=16)
def _read_summaries(key: str, etag: str) -> dict[str, Any]:
    """Cache by course path and COS version, validating each entry independently."""
    raw = get_object_bytes(key, max_bytes=MAX_SUMMARIES_BYTES + 1, raise_on_error=True)
    if not etag or not raw or len(raw) > MAX_SUMMARIES_BYTES:
        raise ValueError("Missing or oversized lesson summaries")
    entries = json.loads(raw)
    if not isinstance(entries, dict):
        raise ValueError("Invalid lesson summaries")
    return entries


def load_summary(lesson_id: str, transcript: Transcript) -> str | None:
    """Return only the authorized lesson's current summary, without blocking other study tools."""
    owner = media_course_id(transcript.object_key)
    if not owner:
        return None
    key = course_prefix(owner) + SUMMARIES_FILE
    try:
        meta = head_object(key) or {}
        etag = meta.get("ETag") or meta.get("Etag")
        if not etag:
            return None
        entry = _read_summaries(key, str(etag)).get(lesson_id)
        if entry is None:
            return None
        item = LessonSummary.model_validate(entry)
        return item.summary if item.revision == transcript.revision else None
    except (OSError, ValueError):
        return None
