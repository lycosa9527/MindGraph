"""Who downloads a course file, and who copies it on the school LAN."""

from unittest.mock import patch

import pytest

from services.features.training.constants import EVENTS_CHANNEL, LAN_USER_CHANNEL
from services.features.training.lan_pack import (
    clean_pack_url,
    decide_claim,
    mark_pack_have,
    push_pack_signal,
)
from services.features.training.sse import frame_from_payload
from tests.test_training_session_store import FakeRedis

_COURSE = "6f2a1c90-db01-4000-8000-00000000db01"
_SLIDE_ID = "6f2a1c90-db01-4000-8000-00000000db02"
_SLIDE = f"/api/training/assets/courses/{_COURSE}/slides/{_SLIDE_ID}.png"


def test_clean_pack_url_keeps_course_files_only() -> None:
    """A classmate can only be asked for a real course asset."""
    assert clean_pack_url(_SLIDE) == _SLIDE
    assert clean_pack_url("/api/training/assets/roles/01-look-here.webp") == (
        "/api/training/assets/roles/01-look-here.webp"
    )
    assert clean_pack_url("https://evil.example/file.png") is None
    assert clean_pack_url("/api/training/assets/courses/not-a-course/slides/x.png") is None


def test_one_teacher_fetches_when_nobody_has_the_file() -> None:
    """The teacher who wins the claim uses the internet. The others wait."""
    assert decide_claim(peers=[], holder=None, user_id=4, claimed=True)["role"] == "fetch"
    waiting = decide_claim(peers=[], holder=4, user_id=9, claimed=False)
    assert waiting == {"role": "wait", "peers": [], "holder": 4}


def test_a_teacher_who_already_has_the_file_is_the_source() -> None:
    """Classmates copy from the teacher who finished, and skip the internet."""
    waiting = decide_claim(peers=[9, 4], holder=None, user_id=1, claimed=False)
    assert waiting == {"role": "wait", "peers": [4, 9], "holder": None}


@pytest.mark.asyncio
async def test_a_signal_reaches_only_that_teacher() -> None:
    """Setup messages ride that teacher's stream. The rest of the class never sees them."""
    redis = FakeRedis()
    with patch("services.features.training.sse.get_async_redis", return_value=redis):
        await push_pack_signal(3, "sess", 4, 9, "offer", '{"type":"offer"}')
        await push_pack_signal(3, "sess", 4, 4, "offer", "{}")
    assert len(redis.published) == 1
    channel, payload = redis.published[0]
    assert channel == LAN_USER_CHANNEL.format(user_id=9)
    frame = frame_from_payload(payload)
    assert frame is not None
    assert frame.startswith("event: lan\n")
    assert '"from":4' in frame
    assert "sess" in frame


@pytest.mark.asyncio
async def test_having_a_file_wakes_the_class_once() -> None:
    """A finished file tells the class once. Nobody has to ask on a timer."""
    redis = FakeRedis()
    with (
        patch("services.features.training.lan_pack.get_async_redis", return_value=redis),
        patch("services.features.training.sse.get_async_redis", return_value=redis),
    ):
        await mark_pack_have(3, "sess", 4, [_SLIDE, "https://evil.example/x.png"])
    assert len(redis.published) == 1
    channel, payload = redis.published[0]
    assert channel == EVENTS_CHANNEL.format(org_id=3)
    frame = frame_from_payload(payload)
    assert frame is not None
    assert frame.startswith("event: pack\n")
    assert _SLIDE in frame
    assert "evil.example" not in frame
