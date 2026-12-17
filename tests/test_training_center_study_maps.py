"""Lesson map citations, frontend identities, and offline generation boundaries."""

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest

from scripts.db import generate_training_maps as generator
from services.features.training_center import study_maps
from services.features.training_center.transcript import Cue, Transcript
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS

_SECTION = SECTIONS[0]
_TRANSCRIPT = Transcript(
    "a" * 64,
    tuple(Cue(i, (i + 1) * 3000, (i + 2) * 3000, f"例句{i}") for i in range(8)),
    _SECTION.object_key,
)


def _outline() -> dict[str, Any]:
    return {
        "children": [
            {"text": f"分支{i}", "cue": i, "children": [{"text": f"要点{i}", "cue": i + 1}]} for i in range(0, 8, 2)
        ]
    }


def _asset() -> dict[str, Any]:
    return {
        **_outline(),
        "topic": _SECTION.title,
        "lesson_id": _SECTION.lesson_id,
        "revision": _TRANSCRIPT.revision,
    }


@pytest.fixture(name="map_file")
def fixture_map_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Emulate versioned COS reads and exclusive publication, with no live network."""
    path = tmp_path / "chapter-01.mindmap.json"

    def head(key: str) -> dict[str, str] | None:
        assert key == f"shared/training-center/lessons/{COURSE_ID}/chapter-01.mindmap.json"
        return {"ETag": hashlib.sha256(path.read_bytes()).hexdigest()} if path.exists() else None

    def put(raw: bytes, key: str, **kwargs: Any) -> bool:
        assert kwargs["content_type"] == "application/json"
        assert kwargs["forbid_overwrite"] and head(key) is None
        path.write_bytes(raw)
        return True

    for module in (study_maps, generator):
        monkeypatch.setattr(module, "head_object", head)
        monkeypatch.setattr(module, "get_object_bytes", lambda *_args, **_kwargs: path.read_bytes())
    monkeypatch.setattr(generator, "upload_bytes", put)
    return path


def test_map_exposes_only_canonical_nodes_and_resolved_anchors(map_file: Path) -> None:
    """Node UUIDs survive reload; anchor times derive from cue starts, not indices."""
    asset = _asset()
    map_file.write_text(json.dumps(asset), encoding="utf-8")
    result = study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT)
    assert result and result == study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT)
    assert result.keys() == {"spec", "anchors"}
    assert result["spec"].keys() == {"topic", "children"}
    assert result["spec"]["topic"] == _SECTION.title
    nodes = [node for branch in result["spec"]["children"] for node in [branch, *branch["children"]]]
    assert all(node.keys() == {"text", "uid", "children"} for node in nodes)
    assert len({UUID(node["uid"]) for node in nodes}) == len(_TRANSCRIPT.cues)
    anchors = {node["uid"]: cue.start_ms for node, cue in zip(nodes, _TRANSCRIPT.cues, strict=True)}
    assert result["anchors"] == {"topic": 0, **anchors}

    changed = replace(_TRANSCRIPT, revision="b" * 64)
    assert study_maps.load_map(_SECTION.lesson_id, changed) is None
    map_file.write_text(json.dumps({**asset, "revision": changed.revision}), encoding="utf-8")
    new_result = study_maps.load_map(_SECTION.lesson_id, changed)
    assert new_result and anchors.keys().isdisjoint(new_result["anchors"])


@pytest.mark.parametrize("cue", [None, True, "1", 1.0, -1, 0, 2, 8])
def test_bad_citation_invalidates_entire_map(map_file: Path, cue: object) -> None:
    """Missing, non-integer, repeated, out-of-order and out-of-range references fail closed."""
    asset = _asset()
    point = asset["children"][0]["children"][0]
    if cue is None:
        del point["cue"]
    else:
        point["cue"] = cue
    map_file.write_text(json.dumps(asset), encoding="utf-8")
    assert study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT) is None


def test_missing_corrupt_wrong_lesson_and_extra_fields(map_file: Path) -> None:
    """Unavailable assets and model-generated timestamps never become jump targets."""
    assert study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT) is None
    map_file.write_bytes(b"{")
    assert study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT) is None
    asset = _asset()
    other = {**asset, "lesson_id": SECTIONS[1].lesson_id, "topic": SECTIONS[1].title}
    map_file.write_text(json.dumps(other), encoding="utf-8")
    assert study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT) is None
    asset["children"][0]["start_ms"] = 9000
    map_file.write_text(json.dumps(asset), encoding="utf-8")
    assert study_maps.load_map(_SECTION.lesson_id, _TRANSCRIPT) is None


def test_batch_retries_validates_and_skips_current(map_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An invalid first draft retries once; reruns and check mode do not initialize a model."""
    invalid = _outline()
    invalid["children"][-1]["cue"] = 99
    model = Mock()
    model.chat = AsyncMock(side_effect=[json.dumps(invalid), json.dumps(_outline())])
    monkeypatch.setattr(generator, "load_transcript", Mock(return_value=_TRANSCRIPT))
    monkeypatch.setattr(generator, "init_redis_sync", Mock())
    monkeypatch.setattr(generator, "llm_service", model)
    assert asyncio.run(generator.run_batch([_SECTION], check=True, jobs=1)) == 1
    assert not map_file.exists()
    model.initialize.assert_not_called()
    assert asyncio.run(generator.run_batch([_SECTION], check=False, jobs=1)) == 0
    assert json.loads(map_file.read_bytes()) == _asset()
    assert "99" in model.chat.await_args.kwargs["system_message"]
    assert "[7] 例句7" in model.chat.await_args.kwargs["prompt"]
    assert asyncio.run(generator.run_batch([_SECTION], check=False, jobs=1)) == 0
    assert asyncio.run(generator.run_batch([_SECTION], check=True, jobs=1)) == 0
    model.initialize.assert_called_once()
    assert model.chat.await_count == 2


def test_shared_map_keys_are_distinct() -> None:
    """Every sidecar is derived from the authorized MP4, never a client path."""
    keys = {study_maps.map_key(section.object_key) for section in SECTIONS}
    assert len(keys) == 30
    assert f"shared/training-center/lessons/{COURSE_ID}/zgq-01-02.mindmap.json" in keys
    with pytest.raises(ValueError):
        study_maps.map_key("shared/training-center/../backup.mp4")


def test_import_never_generates_or_overwrites(map_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit import validates reviewed drafts and will not replace another publisher's work."""
    model = Mock()
    monkeypatch.setattr(generator, "llm_service", model)
    monkeypatch.setattr(generator, "load_transcript", Mock(return_value=_TRANSCRIPT))
    path = map_file.parent / f"{_SECTION.lesson_id}.json"
    path.write_text(json.dumps(_asset()), encoding="utf-8")
    assert asyncio.run(generator.run_batch([_SECTION], False, 1, import_dir=map_file.parent)) == 0
    assert json.loads(map_file.read_bytes()) == _asset()
    map_file.write_bytes(b"invalid")
    assert asyncio.run(generator.run_batch([_SECTION], False, 1, import_dir=map_file.parent)) == 1
    assert map_file.read_bytes() == b"invalid"
    model.initialize.assert_not_called()
