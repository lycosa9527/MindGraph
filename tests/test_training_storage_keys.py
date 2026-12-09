"""Training COS folder key contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from config.cos_env_prefix import cos_app_identity, cos_feature_prefix
from config.settings import config
from services.features.training.courses.constants import DOUBLE_BUBBLE_COURSE_ID
from services.features.training.storage import backend as storage_backend
from services.features.training.storage.backend import (
    STORAGE_COS,
    STORAGE_LOCAL,
    delete_course_prefix,
    put_bytes_sync,
)
from services.features.training.storage.keys import (
    build_object_key,
    course_folder,
    course_id_from_key,
    is_scoped_course_object_key,
    media_type_for_key,
    suffix_for_upload,
    training_public_asset_url,
)


def test_suffix_for_upload_follows_the_content_type() -> None:
    """The checked MIME type names the file, so a .jfif photo is still served as a JPEG."""
    assert suffix_for_upload("slide.PNG", "image/jpeg") == ".jpg"
    assert suffix_for_upload("photo.jfif", "image/jpeg") == ".jpg"
    assert suffix_for_upload("blob", "image/png") == ".png"
    assert suffix_for_upload("scan.TIFF", "application/octet-stream") == ".tiff"
    with pytest.raises(ValueError, match="suffix"):
        suffix_for_upload("blob", "application/octet-stream")


def test_course_folder_and_cover_key() -> None:
    """Cover objects live at courses/{id}/cover.ext."""
    folder = course_folder(DOUBLE_BUBBLE_COURSE_ID)
    assert folder == f"courses/{DOUBLE_BUBBLE_COURSE_ID}"
    key = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "cover", "unused-id", ".png")
    assert key == f"{folder}/cover.png"
    assert is_scoped_course_object_key(key)
    assert course_id_from_key(key) == DOUBLE_BUBBLE_COURSE_ID
    assert training_public_asset_url(key) == f"/api/training/assets/{key}"


def test_slide_and_video_keys_stay_in_course_folder() -> None:
    """Slides and videos stay under the same course prefix."""
    asset_id = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    slide = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "slide", asset_id, "jpg")
    video = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "video", asset_id, ".mp4")
    assert slide == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/slides/{asset_id}.jpg"
    assert video == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/videos/{asset_id}.mp4"
    assert is_scoped_course_object_key(slide)
    assert is_scoped_course_object_key(video)
    voice = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "voice", asset_id, ".mp3")
    music = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "music", asset_id, ".m4a")
    assert voice == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/voice/{asset_id}.mp3"
    assert music == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/music/{asset_id}.m4a"
    assert is_scoped_course_object_key(voice)
    assert is_scoped_course_object_key(music)
    assert suffix_for_upload("narration", "audio/mpeg") == ".mp3"
    mascot = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "mascot", asset_id, ".webp")
    assert mascot == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/mascot/{asset_id}.webp"
    assert is_scoped_course_object_key(mascot)


def test_reject_foreign_or_swapped_keys() -> None:
    """Reject invalid ids, roles, and path traversal."""
    asset_id = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    with pytest.raises(ValueError):
        build_object_key("not-a-uuid", "cover", "x", ".png")
    thumb = build_object_key(DOUBLE_BUBBLE_COURSE_ID, "thumb", asset_id, ".png")
    assert thumb == f"courses/{DOUBLE_BUBBLE_COURSE_ID}/thumbs/{asset_id}.png"
    assert is_scoped_course_object_key(thumb)
    with pytest.raises(ValueError):
        build_object_key(DOUBLE_BUBBLE_COURSE_ID, "avatar", asset_id, ".png")
    assert not is_scoped_course_object_key("showcase/posts/abc/cover.png")
    assert not is_scoped_course_object_key(f"courses/{DOUBLE_BUBBLE_COURSE_ID}/../secret.png")


def test_delete_course_prefix_removes_local_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deleting a course wipes its local media folder."""
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: False)
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "static" / "training" / "courses" / DOUBLE_BUBBLE_COURSE_ID
    folder.mkdir(parents=True)
    (folder / "cover.png").write_bytes(b"png")
    delete_course_prefix(DOUBLE_BUBBLE_COURSE_ID)
    assert not folder.exists()


def test_cos_app_identity_uses_environment_suffix() -> None:
    """Local / test / production already have ENVIRONMENT; reuse that suffix."""
    assert cos_app_identity("production") == "mindgraph"
    assert cos_app_identity("prod") == "mindgraph"
    assert cos_app_identity("test") == "mindgraph-Test"
    assert cos_app_identity("development") == "mindgraph-Dev"
    assert cos_app_identity("dev") == "mindgraph-Dev"


def test_cos_feature_prefix_follows_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Feature prefix is {env}/training unless an override is set."""
    monkeypatch.delenv("COS_ENV_PREFIX", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "test")
    assert cos_feature_prefix("training") == "test/training"
    assert cos_feature_prefix("training", "training/mindgraph-e2e-smoke") == ("training/mindgraph-e2e-smoke")
    with pytest.raises(ValueError):
        cos_feature_prefix("  ")


def test_course_builder_load_from_cos_defaults_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unset COURSE_BUILDER_LOAD_FROM_COS stays on (local WSL sets false in .env)."""
    monkeypatch.delenv("COURSE_BUILDER_LOAD_FROM_COS", raising=False)
    config.refresh_env_cache()
    try:
        assert config.COURSE_BUILDER_LOAD_FROM_COS is True
        monkeypatch.setenv("COURSE_BUILDER_LOAD_FROM_COS", "false")
        config.refresh_env_cache()
        assert config.COURSE_BUILDER_LOAD_FROM_COS is False
    finally:
        config.refresh_env_cache()


def test_course_media_uses_cos_requires_both_gates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """COS credentials alone do not send local course files to the bucket."""
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: True)
    monkeypatch.setattr(type(config), "COURSE_BUILDER_LOAD_FROM_COS", False)
    assert storage_backend.course_media_uses_cos() is False
    monkeypatch.setattr(type(config), "COURSE_BUILDER_LOAD_FROM_COS", True)
    assert storage_backend.course_media_uses_cos() is True
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: False)
    assert storage_backend.course_media_uses_cos() is False


def test_put_bytes_stays_local_when_course_builder_gate_off(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """COURSE_BUILDER_LOAD_FROM_COS=false writes course files to disk only."""
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: True)
    monkeypatch.setattr(storage_backend, "course_media_uses_cos", lambda: False)
    monkeypatch.chdir(tmp_path)
    uploaded: list[str] = []
    monkeypatch.setattr(
        storage_backend,
        "upload_bytes",
        lambda *_args, **_kwargs: uploaded.append("cos") or True,
    )
    key = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/cover.png"
    put_bytes_sync(key, b"png-bytes", content_type="image/png")
    assert not uploaded
    assert storage_backend.storage_backend() == STORAGE_LOCAL
    assert (tmp_path / "static" / "training" / key).read_bytes() == b"png-bytes"


def test_put_bytes_uploads_cos_when_hosted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test/prod persist course files to COS."""
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: True)
    monkeypatch.setattr(storage_backend, "course_media_uses_cos", lambda: True)
    monkeypatch.chdir(tmp_path)
    uploaded: list[str] = []
    monkeypatch.setattr(
        storage_backend,
        "upload_bytes",
        lambda *_args, **_kwargs: uploaded.append("cos") or True,
    )
    key = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/cover.png"
    put_bytes_sync(key, b"png-bytes", content_type="image/png")
    assert uploaded == ["cos"]
    assert storage_backend.storage_backend() == STORAGE_COS
    assert not (tmp_path / "static" / "training" / key).exists()


def test_put_bytes_raises_when_cos_upload_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed COS write does not leave a local copy of the course file."""
    monkeypatch.setattr(storage_backend, "cos_training_enabled", lambda: True)
    monkeypatch.setattr(storage_backend, "course_media_uses_cos", lambda: True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(storage_backend, "upload_bytes", lambda *_args, **_kwargs: False)
    key = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/cover.png"
    with pytest.raises(RuntimeError):
        put_bytes_sync(key, b"png-bytes", content_type="image/png")
    assert not (tmp_path / "static" / "training" / key).exists()


def test_voice_key_is_audio_mpeg() -> None:
    """A voiceover mp3 is served as audio so the browser will play it."""
    key = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/voice/6f2a1c90-db01-4000-8000-00000000db04.mp3"
    assert media_type_for_key(key) == "audio/mpeg"
    webm = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/voice/6f2a1c90-db01-4000-8000-00000000db04.webm"
    assert media_type_for_key(webm) == "audio/webm"


def test_training_prefix_follows_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """COS_TRAINING_PREFIX defaults from ENVIRONMENT; override still wins."""
    monkeypatch.delenv("COS_TRAINING_PREFIX", raising=False)
    monkeypatch.delenv("COS_ENV_PREFIX", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "test")
    config.refresh_env_cache()
    try:
        assert config.COS_TRAINING_PREFIX == "test/training"
        monkeypatch.setenv("ENVIRONMENT", "development")
        config.refresh_env_cache()
        assert config.COS_TRAINING_PREFIX == "dev/training"
        monkeypatch.setenv("COS_TRAINING_PREFIX", "training/mindgraph-e2e-smoke")
        config.refresh_env_cache()
        assert config.COS_TRAINING_PREFIX == "training/mindgraph-e2e-smoke"
    finally:
        config.refresh_env_cache()
