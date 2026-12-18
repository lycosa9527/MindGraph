"""Clip decks stay on disk in development and go to COS on test and production."""

from __future__ import annotations

import pytest

from config.settings import config
from services.features.clip_lessons import storage
from services.infrastructure.utils.spa_handler import PublicStaticFiles

_LESSON = "550e8400-e29b-41d4-a716-446655440000"
_KEY = f"clip-lessons/{_LESSON}/deck.pptx"


def _clear_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COS_ENV_PREFIX", raising=False)
    monkeypatch.delenv("COS_CLIP_TEACHING_PREFIX", raising=False)
    config.refresh_env_cache()


def test_development_video_stays_on_disk(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A development clip is a local file, not a Tencent upload."""
    _clear_prefix(monkeypatch)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")
    key = storage.lesson_video_key(_LESSON, ".mp4")
    try:
        storage.write_local_video(key, b"video-bytes")
        assert storage.local_video_file(key).read_bytes() == b"video-bytes"
        assert storage.video_media_type(key) == "video/mp4"
        next_key = storage.lesson_video_key(_LESSON, ".mp4")
        storage.write_local_video(next_key, b"new")
        assert storage.local_video_file(key).read_bytes() == b"video-bytes"
        assert storage.local_video_file(next_key).read_bytes() == b"new"
        assert storage.video_media_type(f"clip-lessons/{_LESSON}/video.mp4") == "video/mp4"
        public = PublicStaticFiles(directory=tmp_path)
        assert public.lookup_path(key) == ("", None)
        assert public.lookup_path(f"other/../{next_key}") == ("", None)
    finally:
        config.refresh_env_cache()


def test_missing_credentials_write_local_disk(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without COS credentials the deck stays on disk."""
    _clear_prefix(monkeypatch)
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: False)
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")

    def _reject_upload(*_args, **_kwargs) -> bool:
        raise AssertionError("missing credentials must not upload clip decks")

    monkeypatch.setattr(storage, "upload_bytes", _reject_upload)
    storage.put_object(_KEY, b"pptx-bytes", "application/vnd.ms-powerpoint")
    assert storage.read_object(_KEY) == b"pptx-bytes"
    storage.delete_object_key(_KEY)
    assert storage.read_object(_KEY) is None


def test_configured_host_uses_shared_prefix(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dev, test, and production share one COS folder for the video and the deck."""
    _clear_prefix(monkeypatch)
    monkeypatch.setenv("ENVIRONMENT", "development")
    config.refresh_env_cache()
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    captured: dict[str, object] = {}

    def _upload(data: bytes, key: str, **_kwargs) -> bool:
        captured["data"] = data
        captured["key"] = key
        return True

    monkeypatch.setattr(storage, "upload_bytes", _upload)
    monkeypatch.setattr(storage, "delete_object", lambda key: captured.setdefault("deleted", key) == key)
    try:
        storage.put_object(_KEY, b"pptx-bytes", "application/vnd.ms-powerpoint")
        assert captured["key"] == f"shared/clip-teaching/{_KEY}"
        assert captured["data"] == b"pptx-bytes"
        assert not (tmp_path / "clip-lessons").exists()
        shared = f"clip-lessons/{_LESSON}/video.mp4"
        storage.delete_object_key(shared)
        assert "deleted" not in captured
        private = storage.lesson_video_key(_LESSON, ".mp4")
        storage.delete_object_key(private)
        assert captured["deleted"] == f"shared/clip-teaching/{private}"
    finally:
        config.refresh_env_cache()
