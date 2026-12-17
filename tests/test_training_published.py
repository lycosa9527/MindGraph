"""Publish freezes the slides learners see; autosave only edits the draft."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from models.domain.auth import User
from models.domain.training import TrainingCourse
from routers.api.training_course_routes import get_training_course, publish_training_course
from services.features.training.courses.published import (
    has_unpublished_changes,
    is_published,
    publish_course,
    published_steps,
)
from services.features.training.courses.serialize import serialize_course
from services.learning_space.glasses_play import glasses_voice_path

COURSE_ID = "6f2a1c90-db01-4000-8000-00000000c0de"


def _user() -> User:
    return cast(User, SimpleNamespace(id=1, role="superadmin", organization_id=None, preferred_language="zh"))


def _step(step_id: str, position: int, **payload: object) -> SimpleNamespace:
    return SimpleNamespace(id=step_id, position=position, step_type="slide", payload=dict(payload))


def _course(*steps: SimpleNamespace) -> TrainingCourse:
    return cast(
        TrainingCourse,
        SimpleNamespace(
            id=COURSE_ID,
            title={"zh": "课程", "en": "Course"},
            description={"zh": "", "en": ""},
            status="draft",
            is_system=False,
            cover_asset_id=None,
            assets=[],
            steps=list(steps),
            updated_at=None,
            published=None,
            published_at=None,
            draft_version=0,
        ),
    )


def _rls(db: AsyncMock) -> AsyncMock:
    context = AsyncMock()
    context.__aenter__ = AsyncMock(return_value=db)
    context.__aexit__ = AsyncMock(return_value=None)
    return context


def test_publish_freezes_the_draft_slides() -> None:
    """Edits after publish stay in the draft until the next publish."""
    course = _course(_step("a", 0, notes="one"), _step("b", 1, notes="two"))
    assert not is_published(course)
    assert has_unpublished_changes(course)
    publish_course(course, datetime(2026, 1, 1, tzinfo=UTC))
    assert course.status == "ready"
    assert is_published(course)
    assert not has_unpublished_changes(course)
    course.steps[0].payload["notes"] = "edited"
    assert has_unpublished_changes(course)
    assert [step.payload["notes"] for step in published_steps(course)] == ["one", "two"]


def test_thumbnail_refresh_is_not_a_change() -> None:
    """A new filmstrip thumbnail alone does not ask the author to publish again."""
    course = _course(_step("a", 0, thumb_id="t1"))
    publish_course(course)
    course.steps[0].payload["thumb_id"] = "t2"
    assert not has_unpublished_changes(course)


def test_playable_published_steps_skip_hidden_slides() -> None:
    """A class plays the published slides without the hidden ones."""
    course = _course(_step("a", 0), _step("b", 1, hidden=True), _step("c", 2))
    publish_course(course)
    assert [step.id for step in published_steps(course, playable=True)] == ["a", "c"]
    assert [step.id for step in published_steps(course)] == ["a", "b", "c"]


def test_serialize_published_reads_the_frozen_copy() -> None:
    """The builder sees the draft; learners see the published slides."""
    course = _course(_step("a", 0, notes="old"))
    publish_course(course)
    course.steps[0].payload["notes"] = "new"
    draft = serialize_course(course)
    learner = serialize_course(course, published=True)
    assert [step["notes"] for step in draft["steps"]] == ["new"]
    assert draft["unpublished_changes"] is True
    assert [step["notes"] for step in learner["steps"]] == ["old"]
    assert "unpublished_changes" not in learner


def test_live_glasses_voice_path_names_the_published_copy() -> None:
    """Live glasses fetch the recording from the published slides."""
    assert glasses_voice_path(COURSE_ID, 2).endswith("index=2")
    assert glasses_voice_path(COURSE_ID, 2, live=True).endswith("index=2&live=1")


@pytest.mark.asyncio
async def test_publish_route_rejects_an_empty_course() -> None:
    """A course without slides has nothing to publish."""
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_edit_training_course", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=_course())),
    ):
        with pytest.raises(HTTPException) as exc:
            await publish_training_course(COURSE_ID, _user())
    assert exc.value.status_code == 400
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_publish_route_freezes_and_commits() -> None:
    """Publishing commits the frozen slides and reports no pending changes."""
    course = _course(_step("a", 0))
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_edit_training_course", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=course)),
    ):
        body = await publish_training_course(COURSE_ID, _user())
    db.commit.assert_awaited()
    assert body["status"] == "ready"
    assert body["published_at"]
    assert body["unpublished_changes"] is False


@pytest.mark.asyncio
async def test_published_view_needs_a_publish() -> None:
    """The class launcher cannot open a course that was never published."""
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=_course(_step("a", 0)))),
    ):
        with pytest.raises(HTTPException) as exc:
            await get_training_course(COURSE_ID, view="published", current_user=_user())
    assert exc.value.status_code == 409
