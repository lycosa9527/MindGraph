"""Face-to-face note bytes stay a single markdown artifact."""

from collections.abc import AsyncIterator
from unittest.mock import patch

import pytest

from services.features.mindmate_seminar.face_chat_audio import (
    face_chat_audio_filename,
    validate_face_chat_wav,
)
from services.features.mindmate_seminar.face_chat_files import (
    clear_face_chat_locks_after_restart,
    clip_face_chat_fanout,
    face_chat_body,
    release_face_chat_for_user,
    face_chat_lock_decision,
    face_chat_text_frame,
    normalize_face_chat_filename,
    parse_face_chat_lock,
)


def test_face_chat_audio_name_points_at_the_transcript() -> None:
    """The WAV name is the transcript file id, so a later edit can find both."""
    parent = "11111111-1111-1111-1111-111111111111"
    assert face_chat_audio_filename(parent) == f"{parent}.wav"


def test_face_chat_wav_requires_a_wave_header() -> None:
    """Only a WAV recording is stored. A short or non-WAV body is rejected."""
    wav = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 32
    assert validate_face_chat_wav(wav) == wav
    with pytest.raises(ValueError, match="file_type"):
        validate_face_chat_wav(b"not-a-wav")


def test_face_chat_filename_is_markdown() -> None:
    """A bare stem gets .md, and an existing .md name is left alone."""
    assert normalize_face_chat_filename("面聊记录-20261030-1806") == "面聊记录-20261030-1806.md"
    assert normalize_face_chat_filename("notes.md") == "notes.md"
    assert normalize_face_chat_filename("") == "face-chat.md"


def test_face_chat_body_rejects_blank_text() -> None:
    """Whitespace is not a transcript."""
    with pytest.raises(ValueError, match="empty_reply"):
        face_chat_body("   ")


def test_face_chat_body_is_utf8() -> None:
    """The saved bytes are the transcript encoded as UTF-8."""
    assert face_chat_body("说话人1：你好") == "说话人1：你好".encode("utf-8")


def test_face_chat_lock_parse_keeps_file_id() -> None:
    """A lock value is user id, token, and the file id, or absent when junk."""
    assert parse_face_chat_lock("7|token-a|file-1") == (7, "token-a", "file-1")
    assert parse_face_chat_lock(b"7|token-a|") == (7, "token-a", "")
    assert parse_face_chat_lock("not-a-lock") is None
    assert parse_face_chat_lock(None) is None


def test_face_chat_fanout_keeps_the_newest_lines() -> None:
    """A long transcript shared on the seminar socket keeps its tail."""
    body = "甲" * 50_000
    clipped = clip_face_chat_fanout(body)
    assert len(clipped) == 48_000
    assert clipped == body[-48_000:]
    frame = face_chat_text_frame(3, "林老师", "file-1", clipped)
    assert frame["type"] == "face_chat_live"
    assert frame["user_id"] == 3
    assert frame["content"] == clipped


def test_face_chat_lock_one_recorder() -> None:
    """The same token may refresh. Another teacher or a late refresh is busy."""
    holder = (4, "token-a", "file-1")
    assert face_chat_lock_decision(None, 4, "token-a", refresh=False) == "acquire"
    assert face_chat_lock_decision(None, 4, "token-a", refresh=True) == "busy"
    assert face_chat_lock_decision(holder, 4, "token-a", refresh=False) == "refresh"
    assert face_chat_lock_decision(holder, 4, "token-b", refresh=False) == "busy"
    assert face_chat_lock_decision(holder, 9, "token-a", refresh=True) == "busy"


class _RestartRedis:
    """Enough of the async client for the startup sweep."""

    def __init__(self, *, owned: bool) -> None:
        self.owned = owned
        self.deleted: list[object] = []

    async def set(self, *_args: object, **_kwargs: object) -> bool:
        """Claim the one-worker sweep lock."""
        return self.owned

    def scan_iter(self, *, match: str, count: int) -> AsyncIterator[str]:
        """Yield the lock and preview left by the previous process."""

        async def _keys() -> AsyncIterator[str]:
            if count < 1:
                return
            if match.endswith("face_chat:*"):
                yield "mindmate_seminar:face_chat:ROOM"
                return
            yield "mindmate_seminar:face_chat_preview:ROOM"

        return _keys()

    async def delete(self, *keys: object) -> int:
        """Record the keys the sweep asked Redis to remove."""
        self.deleted.extend(keys)
        return len(keys)


@pytest.mark.asyncio
async def test_restart_clears_orphaned_face_chat_locks() -> None:
    """A process restart drops recorder locks that outlived the microphone."""
    redis = _RestartRedis(owned=True)
    with patch(
        "services.features.mindmate_seminar.face_chat_files.get_async_redis",
        return_value=redis,
    ):
        deleted = await clear_face_chat_locks_after_restart()
    assert deleted == 2
    assert redis.deleted == [
        "mindmate_seminar:face_chat:ROOM",
        "mindmate_seminar:face_chat_preview:ROOM",
    ]


@pytest.mark.asyncio
async def test_restart_sweep_runs_once() -> None:
    """A second worker in the same boot leaves the keys to the first sweep."""
    redis = _RestartRedis(owned=False)
    with patch(
        "services.features.mindmate_seminar.face_chat_files.get_async_redis",
        return_value=redis,
    ):
        deleted = await clear_face_chat_locks_after_restart()
    assert deleted == 0
    assert not redis.deleted


class _LeaveRedis:
    """Lock store that drops a value only when the user prefix matches."""

    def __init__(self, raw: str) -> None:
        self.raw = raw

    async def eval(self, _script: str, _nkeys: int, key: str, prefix: str) -> int:
        """Delete the lock when it belongs to this user."""
        if not key or not self.raw.startswith(prefix):
            return 0
        self.raw = ""
        return 1

    async def delete(self, _key: str) -> int:
        """Accept a preview clear."""
        return 1


@pytest.mark.asyncio
async def test_leave_releases_only_that_recorders_lock() -> None:
    """Leaving drops this teacher's lock and tells the room recording stopped."""
    redis = _LeaveRedis("4|token|file")
    frames: list[dict[str, object]] = []

    async def _broadcast(_code: str, frame: dict[str, object]) -> None:
        frames.append(frame)

    with (
        patch(
            "services.features.mindmate_seminar.face_chat_files.get_async_redis",
            return_value=redis,
        ),
        patch(
            "services.features.mindmate_seminar.face_chat_files.broadcast_to_all",
            _broadcast,
        ),
    ):
        assert await release_face_chat_for_user("ROOM", 4) is True
        assert await release_face_chat_for_user("ROOM", 9) is False
    assert frames == [
        {
            "type": "face_chat_status",
            "phase": "stopped",
            "user_id": 4,
            "name": "",
            "file_id": "",
        }
    ]
