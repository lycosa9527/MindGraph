"""SCORM 1.2 course package: manifest, player, and the editable course file."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager

from services.features.training.courses.scorm_pack import assemble_scorm_zip

_COURSE_ID = "6f2a1c90-db01-4000-8000-00000000db01"


def _course() -> dict:
    return {
        "id": _COURSE_ID,
        "title": "双气泡",
        "title_i18n": {"zh": "双气泡", "en": "Double bubble"},
        "description_i18n": {"zh": "对比", "en": "Compare"},
        "status": "ready",
        "steps": [
            {
                "id": "step-1",
                "position": 0,
                "type": "canvas",
                "diagram_type": "double_bubble_map",
                "hidden": False,
                "voice_asset_id": "voice-1",
                "voice_url": "/api/training/assets/courses/x/voice/voice-1.mp3",
                "thumb_id": "thumb-1",
                "vod_media_id": "vod-1",
                "topic_options": [
                    {
                        "id": "opt-1",
                        "label": "ice vs water",
                        "item_a": "ice",
                        "item_b": "water",
                        "spec": {"nodes": [{"id": "left-topic"}]},
                        "spec_key": "ice\0water",
                    }
                ],
                "overlays": [
                    {"kind": "role", "role": "01-look-here", "src": "/api/training/assets/roles/01-look-here.webp"},
                    {"kind": "image", "asset_id": "pic-1", "src": "/api/training/assets/pic"},
                ],
            },
            {
                "id": "step-2",
                "position": 1,
                "type": "slide",
                "hidden": True,
                "asset_id": "slide-1",
                "asset_url": "/api/training/assets/slide",
            },
        ],
    }


@contextmanager
def _zip() -> Iterator[zipfile.ZipFile]:
    """Open the sample package."""
    blob = assemble_scorm_zip(
        _course(),
        cover_id="cover-1",
        asset_bytes={
            "voice-1": (b"audio", "audio/mpeg", "courses/x/voice/voice-1.mp3"),
            "thumb-1": (b"thumb", "image/jpeg", "courses/x/thumbs/thumb-1.jpg"),
            "pic-1": (b"pic", "image/png", "courses/x/media/pic-1.png"),
            "slide-1": (b"slide", "image/png", "courses/x/slides/slide-1.png"),
            "cover-1": (b"cover", "image/png", "courses/x/cover.png"),
            "orphan": (b"nope", "image/png", "courses/x/media/orphan.png"),
        },
        role_bytes={"01-look-here": b"webp"},
    )
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        yield archive


def test_manifest_is_one_scorm_12_sco() -> None:
    """The zip is one SCORM 1.2 SCO that launches index.html."""
    with _zip() as archive:
        manifest = archive.read("imsmanifest.xml").decode("utf-8")
        assert "<schema>ADL SCORM</schema>" in manifest
        assert "<schemaversion>1.2</schemaversion>" in manifest
        assert 'adlcp:scormtype="sco"' in manifest
        assert 'href="index.html"' in manifest
        assert "双气泡" in manifest
        assert "index.html" in archive.namelist()
        assert b"LMSInitialize" in archive.read("index.html")


def test_course_json_keeps_the_editable_course_and_skips_hidden_playback() -> None:
    """course.json keeps specs and asset ids. Playback skips a hidden slide."""
    with _zip() as archive:
        document = json.loads(archive.read("course.json"))
        assert document["format"] == "mindgraph-course"
        assert document["scorm"] == "1.2"
        assert document["title_i18n"]["zh"] == "双气泡"
        assert document["cover_asset_id"] == "cover-1"
        assert document["pack"]["play"] == [0]
        step = document["steps"][0]
        assert step["topic_options"][0]["spec"]["nodes"][0]["id"] == "left-topic"
        assert "voice_url" not in step
        assert step["overlays"][0].get("src") is None
        files = document["pack"]["files"]
        assert files["voice-1"]["path"] == "assets/voice-1.mp3"
        assert files["slide-1"]["path"] == "assets/slide-1.png"
        assert "orphan" not in files
        assert document["pack"]["roles"]["01-look-here"] == "roles/01-look-here.webp"
        assert {"kind": "vod", "id": "vod-1"} in document["pack"]["missing"]
        names = set(archive.namelist())
        assert "assets/voice-1.mp3" in names
        assert "assets/slide-1.png" in names
        assert "roles/01-look-here.webp" in names
        assert archive.read("assets/voice-1.mp3") == b"audio"


def test_missing_asset_is_listed_and_left_out_of_the_zip() -> None:
    """A file the server cannot read is named in missing and omitted from the zip."""
    blob = assemble_scorm_zip(
        _course(),
        cover_id=None,
        asset_bytes={},
        role_bytes={},
    )
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        document = json.loads(archive.read("course.json"))
        names = archive.namelist()
    missing = document["pack"]["missing"]
    assert {"kind": "asset", "id": "voice-1"} in missing
    assert {"kind": "role", "id": "01-look-here"} in missing
    assert {"kind": "vod", "id": "vod-1"} in missing
    assert not any(name.startswith("assets/") for name in names)
