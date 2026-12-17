"""Read the completed Markdown sidecar of a shared course video."""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache

from services.features.training_center.shared_catalog import object_key_allowed
from services.utils.tencent_cos_client import get_object_bytes, head_object

_ROW = re.compile(r"\[(\d{2}):([0-5]\d):([0-5]\d)\]\s+(.+)")
_COMPLETE = "<!-- zgq-transcript-complete -->"


@dataclass(frozen=True, slots=True)
class Cue:
    """One or more sentences that begin in the same second."""

    id: int
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True, slots=True)
class Transcript:
    """A revision binds every cue reference to one source file."""

    revision: str
    cues: tuple[Cue, ...]
    object_key: str = ""


def parse_transcript(raw: bytes, object_key: str, duration_ms: int) -> Transcript | None:
    """Drop metadata; reject incomplete, mismatched or out-of-order transcripts."""
    try:
        markdown = raw.decode("utf-8-sig").rstrip()
    except UnicodeDecodeError:
        return None
    header, _, body = markdown.partition("## 转写")
    if f"- 对象：{object_key}" not in header.splitlines() or not body.endswith(_COMPLETE):
        return None
    starts: list[int] = []
    lines: list[list[str]] = []
    for line in body.removesuffix(_COMPLETE).splitlines():
        if not line.strip():
            continue
        match = _ROW.fullmatch(line.strip())
        if not match:
            return None
        hours, minutes, seconds, text = match.groups()
        start = (int(hours) * 3600 + int(minutes) * 60 + int(seconds)) * 1000
        if start >= duration_ms or (starts and start < starts[-1]):
            return None
        if not starts or start != starts[-1]:
            starts.append(start)
            lines.append([])
        lines[-1].append(text)
    if not starts:
        return None
    ends = [*starts[1:], duration_ms]
    cues = tuple(Cue(i, start, ends[i], " ".join(lines[i])) for i, start in enumerate(starts))
    return Transcript(hashlib.sha256(raw).hexdigest(), cues, object_key)


@lru_cache(maxsize=64)
def _read_revision(object_key: str, duration_ms: int, etag: str) -> Transcript | None:
    """COS ETag is part of the cache key even if the video path never changes."""
    if not etag:
        return None
    raw = get_object_bytes(f"{object_key[:-4]}.md", max_bytes=524288, raise_on_error=True)
    return parse_transcript(raw, object_key, duration_ms) if raw else None


def load_transcript(object_key: str, duration_ms: int) -> Transcript | None:
    """Only derive keys from authorized lesson records. Run outside the event loop."""
    if not object_key_allowed(object_key) or duration_ms <= 0:
        return None
    meta = head_object(f"{object_key[:-4]}.md") or {}
    etag = meta.get("ETag") or meta.get("Etag")
    if not etag:
        return None
    return _read_revision(object_key, duration_ms, str(etag))
