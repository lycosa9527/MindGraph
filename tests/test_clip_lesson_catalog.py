"""Shared clip catalog: one recording, one stable key, one lesson id per organization."""

from __future__ import annotations

import json

from services.features.clip_lessons.catalog import org_lesson_id, parse_shared_clips, shared_video_key

_ID = "bc719e9b-cba6-51ad-9c87-94ada6174494"


def test_shared_clip_keeps_the_stable_video_key() -> None:
    """A renamed file or a foreign object key is not a shared course."""
    payload = {
        "updated_at": "2026-12-18T00:00:00+00:00",
        "lessons": [
            {"id": _ID, "title": "数学分会场 1", "object_key": shared_video_key(_ID), "sort_order": 0},
        ],
    }
    parsed = parse_shared_clips(json.dumps(payload).encode())
    assert parsed == [{"id": _ID, "title": "数学分会场 1", "object_key": shared_video_key(_ID), "sort_order": 0}]
    payload["lessons"][0]["object_key"] = f"clip-lessons/{_ID}/video-abc.mp4"
    assert not parse_shared_clips(json.dumps(payload).encode())
    assert org_lesson_id(1, _ID) != org_lesson_id(2, _ID)
