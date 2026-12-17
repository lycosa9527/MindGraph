"""Read published COS map sidecars. Only the offline publisher may create assets."""

from functools import lru_cache
from typing import Any
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from services.features.training_center.shared_catalog import object_key_allowed
from services.features.training_center.transcript import Transcript
from services.utils.tencent_cos_client import get_object_bytes, head_object

MAX_MAP_BYTES = 128 * 1024


def map_key(object_key: str) -> str:
    """The same private shared prefix as the lesson and its timed transcript."""
    if not object_key_allowed(object_key):
        raise ValueError("Invalid course media key")
    return f"{object_key[:-4]}.mindmap.json"


class _Point(BaseModel):
    """A label and its source, never a model-generated time or node ID."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    text: str = Field(min_length=2, max_length=36, pattern=r"[\u4e00-\u9fff]")
    cue: int = Field(ge=0)


class _Branch(_Point):
    """A chronological section of the lesson and its supporting points."""

    children: list[_Point] = Field(min_length=1, max_length=4)


class MapOutline(BaseModel):
    """Strict model output; the generator supplies the trusted topic and revision."""

    model_config = ConfigDict(extra="forbid", strict=True)
    children: list[_Branch] = Field(min_length=4, max_length=8)


class MapAsset(MapOutline):
    """Backend-only representation. Resolve every cue against the current transcript."""

    lesson_id: str
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    topic: str = Field(min_length=1, max_length=200)

    def resolve(self, transcript: Transcript) -> dict[str, Any]:
        """Validate citations and convert to frontend mind_map format without leaking metadata."""
        if self.revision != transcript.revision:
            raise ValueError("Lesson or transcript revision mismatch")
        namespace = uuid5(UUID(self.lesson_id), self.revision)
        anchors = {"topic": 0}
        previous = -1

        def node(point: _Point) -> dict[str, Any]:
            nonlocal previous
            if point.cue >= len(transcript.cues) or point.cue <= previous:
                raise ValueError(f"字幕编号 {point.cue} 超出范围、重复或未按顺序引用（前一编号 {previous}）")
            cue = transcript.cues[point.cue]
            if cue.id != point.cue or not 0 <= cue.start_ms < cue.end_ms <= transcript.cues[-1].end_ms:
                raise ValueError(f"字幕编号 {point.cue} 无效")
            previous = point.cue
            uid = str(uuid5(namespace, str(cue.id)))
            anchors[uid] = cue.start_ms
            children = [node(child) for child in point.children] if isinstance(point, _Branch) else []
            return {"uid": uid, "text": point.text, "children": children}

        spec = {"topic": self.topic, "children": [node(branch) for branch in self.children]}
        return {"spec": spec, "anchors": anchors}


@lru_cache(maxsize=64)
def _read_asset(key: str, etag: str) -> MapAsset:
    """Use the object version to invalidate cached content even for editorial-only changes."""
    raw = get_object_bytes(key, max_bytes=MAX_MAP_BYTES + 1, raise_on_error=True)
    if not etag or not raw or len(raw) > MAX_MAP_BYTES:
        raise ValueError("Missing or oversized study map")
    return MapAsset.model_validate_json(raw)


def load_map(lesson_id: str, transcript: Transcript) -> dict[str, Any] | None:
    """Never use a local fallback or an asset belonging to another lesson or transcript."""
    try:
        key = map_key(transcript.object_key)
        meta = head_object(key) or {}
        etag = meta.get("ETag") or meta.get("Etag")
        if not etag:
            return None
        asset = _read_asset(key, str(etag))
        if asset.lesson_id != lesson_id:
            return None
        return asset.resolve(transcript)
    except (OSError, ValueError):
        return None
