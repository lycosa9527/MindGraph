"""Clip-teaching rules: trim, chapters, replies, and the clip-teaching feature gate."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from models.domain.auth import User
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.rules import (
    ChapterDraft,
    CommentBody,
    FrameMark,
    assert_reply_target,
    can_delete_comment,
    contains_time,
    drop_chapters_outside,
    normalize_chapters,
    parse_lesson_id,
    require_manager,
    require_organization_id,
    validate_trim,
)
from services.infrastructure.http.feature_gate import feature_flag_gate


def _request(path: str) -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 123),
        "server": ("test", 80),
    }
    return Request(scope)


def test_trim_rejects_an_end_that_is_not_after_the_start() -> None:
    """A playback window must move forward."""
    assert validate_trim(1000, None) == (1000, None)
    assert validate_trim(0, 5000) == (0, 5000)
    with pytest.raises(ClipLessonError) as caught:
        validate_trim(4000, 4000)
    assert caught.value.code == "trim_invalid"


def test_chapters_reject_duplicates_and_points_outside_the_trim() -> None:
    """Chapter starts are unique and sit inside the saved window."""
    trimmed = normalize_chapters(
        [ChapterDraft("结尾", 8000), ChapterDraft("开场", 1000)],
        0,
        9000,
    )
    assert [row.start_ms for row in trimmed] == [1000, 8000]
    with pytest.raises(ClipLessonError) as duplicate:
        normalize_chapters(
            [ChapterDraft("甲", 1000), ChapterDraft("乙", 1000)],
            0,
            None,
        )
    assert duplicate.value.code == "chapter_invalid"
    with pytest.raises(ClipLessonError):
        normalize_chapters([ChapterDraft("太早", 100)], 1000, 5000)


def test_saving_a_tighter_trim_drops_chapters_outside_it() -> None:
    """Chapters that no longer sit in the window are removed."""
    kept = drop_chapters_outside(
        [ChapterDraft("甲", 500), ChapterDraft("乙", 2500), ChapterDraft("丙", 9000)],
        1000,
        8000,
    )
    assert [row.title for row in kept] == ["乙"]


def test_replies_only_attach_to_a_live_root_on_the_same_lesson() -> None:
    """A reply to a reply is rejected."""
    assert_reply_target(
        parent_lesson_id="lesson",
        lesson_id="lesson",
        parent_parent_id=None,
        parent_deleted=False,
    )
    with pytest.raises(ClipLessonError) as depth:
        assert_reply_target(
            parent_lesson_id="lesson",
            lesson_id="lesson",
            parent_parent_id=4,
            parent_deleted=False,
        )
    assert depth.value.code == "reply_depth"
    with pytest.raises(ClipLessonError) as missing:
        assert_reply_target(
            parent_lesson_id="other",
            lesson_id="lesson",
            parent_parent_id=None,
            parent_deleted=False,
        )
    assert missing.value.code == "parent_not_found"


def test_management_and_moderation_are_independent_of_lesson_ownership() -> None:
    """Only school administrators manage; ordinary members can delete their own notes."""
    admin = cast(User, SimpleNamespace(id=1, role="school_admin", organization_id=9))
    teacher = cast(User, SimpleNamespace(id=2, role="teacher", organization_id=9))
    assert require_manager(admin) == 9
    assert require_organization_id(teacher) == 9
    assert can_delete_comment(teacher, 2)
    assert not can_delete_comment(teacher, 1)
    assert can_delete_comment(admin, 2)
    for role in ("teacher", "superadmin", "student"):
        with pytest.raises(ClipLessonError, match="forbidden"):
            require_manager(cast(User, SimpleNamespace(role=role, organization_id=9)))
    with pytest.raises(ClipLessonError, match="forbidden"):
        require_organization_id(cast(User, SimpleNamespace(role="student", organization_id=9)))
    with pytest.raises(ClipLessonError, match="organization_required"):
        require_manager(cast(User, SimpleNamespace(role="school_admin", organization_id=None)))


def test_observation_boundaries_are_half_open() -> None:
    """An exact split belongs to the right occurrence, except as a range end."""
    assert contains_time(0, 1000, 0, 1000)
    assert not contains_time(0, 1000, 1000, None)
    assert contains_time(1000, None, 1000, None)
    assert not contains_time(0, 1000, 999, 1001)
    assert not contains_time(0, None, 50, 50)
    assert not contains_time(0, None, 50, 49)


def test_only_anchored_roots_can_be_mark_or_tag_only() -> None:
    """Textless timed observations are meaningful, unanchored marks and timed replies are not."""
    mark = FrameMark(kind="box", x=0, y=0.4, x2=1, y2=0.5)
    draft = CommentBody(slice_id=uuid4(), start_ms=0, source_version=1, marks=[mark])
    draft.validate_content()
    draft.marks = []
    draft.tags = ["等待时间"]
    draft.validate_content()
    draft.parent_id = 1
    draft.body = "reply"
    for invalid in (
        draft,
        CommentBody(body=" "),
        CommentBody(marks=[mark]),
        CommentBody(body="reply", parent_id=1, tags=["tag"]),
        CommentBody(body="note", start_ms=0),
        CommentBody(body="note", slice_id=uuid4(), start_ms=0),
    ):
        with pytest.raises(ClipLessonError):
            invalid.validate_content()
    with pytest.raises(ValidationError):
        CommentBody(tags=["   "])


@pytest.mark.parametrize("invalid", [-0.01, 1.01, float("nan"), float("inf"), True, "0.2"])
def test_frame_marks_require_normalized_numbers(invalid: object) -> None:
    """Coordinates are finite numbers between zero and one."""
    with pytest.raises(ValidationError):
        FrameMark.model_validate({"kind": "pin", "x": invalid, "y": 0, "x2": 0, "y2": 1})


def test_lesson_ids_are_uuids() -> None:
    """A non-UUID path does not reach storage."""
    parsed = parse_lesson_id("550e8400-e29b-41d4-a716-446655440000")
    assert parsed == "550e8400-e29b-41d4-a716-446655440000"
    with pytest.raises(ClipLessonError) as caught:
        parse_lesson_id("../deck")
    assert caught.value.code == "not_found"


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["", "/lesson/sequence", "/lesson/video", "/lesson/comments"])
async def test_feature_gate_blocks_clip_lessons_when_flag_is_off(path: str) -> None:
    """The online library can stay on while clip teaching is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_CLIP_TEACHING=False, FEATURE_VOD=True),
    ):
        response = await feature_flag_gate(_request("/api/clip-teaching" + path), call_next)
    assert response.status_code == 404
    call_next.assert_not_called()


@pytest.mark.asyncio
async def test_feature_gate_allows_clip_lessons_when_flag_is_on() -> None:
    """Clip teaching does not require the admin video library."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_CLIP_TEACHING=True, FEATURE_VOD=False),
    ):
        await feature_flag_gate(_request("/api/clip-teaching"), call_next)
    call_next.assert_awaited()
