"""Course cover generation: prompt shape and the author-only route."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from models.domain.auth import User
from routers.api.training_course_routes import CoverBody, generate_course_cover
from services.features.training.courses.constants import DOUBLE_BUBBLE_COURSE_ID
from services.features.training.courses.cover_image import (
    COVER_IMAGE_MODEL,
    COVER_IMAGE_SIZE,
    cover_prompt,
)
from services.infrastructure.http.error_handler import LLMProviderError


def _user(role: str) -> User:
    """Lightweight user stand-in."""
    return cast(User, SimpleNamespace(id=1, role=role, organization_id=10, name=role))


def _rls(db: AsyncMock) -> AsyncMock:
    """Async context manager that yields the given session mock."""
    context = AsyncMock()
    context.__aenter__ = AsyncMock(return_value=db)
    context.__aexit__ = AsyncMock(return_value=None)
    return context


def _cover_body(**overrides: str) -> CoverBody:
    """Cover request for the seeded course."""
    fields = {
        "course_id": DOUBLE_BUBBLE_COURSE_ID,
        "title": "互动课程",
        "description": "简介",
    }
    fields.update(overrides)
    return CoverBody.model_validate(fields)


def test_cover_model_is_wan_image_pro() -> None:
    """Covers call the Wan still model, not the video model."""
    assert COVER_IMAGE_MODEL == "wan2.7-image-pro"


def test_cover_size_matches_the_course_card() -> None:
    """The catalog thumb is a small 16:10 card, so the still stays near Wan's floor."""
    assert COVER_IMAGE_SIZE == "1024*640"


def test_cover_prompt_includes_title_and_description() -> None:
    """The still prompt carries the course title and a trimmed description."""
    prompt = cover_prompt("互动课程", "  十月更新介绍  ")
    assert "互动课程" in prompt
    assert "十月更新介绍" in prompt
    assert "16:10" in prompt


def test_cover_prompt_skips_blank_description() -> None:
    """An empty description does not add an intro line."""
    prompt = cover_prompt("互动课程", "   ")
    assert "课程简介" not in prompt


@pytest.mark.asyncio
async def test_cover_route_stores_png_on_the_course() -> None:
    """The still is written through course storage and bound as the cover."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID, assets=[])
    asset = SimpleNamespace(id="cover-asset")
    db = AsyncMock()
    stored: list[tuple[str, bytes]] = []

    async def _put(key: str, data: bytes, **_kwargs: str) -> str:
        stored.append((key, data))
        return key

    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_course_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch(
            "routers.api.training_course_routes.generate_course_cover_png",
            new=AsyncMock(return_value=b"\x89PNG"),
        ),
        patch("routers.api.training_course_routes.put_bytes", new=AsyncMock(side_effect=_put)),
        patch(
            "routers.api.training_course_routes.add_asset",
            new=AsyncMock(return_value=asset),
        ) as add,
    ):
        body = await generate_course_cover(_cover_body(), current_user=_user("superadmin"))
    assert stored[0][0].endswith("/cover.png")
    assert stored[0][1] == b"\x89PNG"
    called = add.await_args
    assert called is not None
    assert called.kwargs["role"] == "cover"
    assert body["id"] == "cover-asset"
    assert body["url"].endswith("/cover.png")


@pytest.mark.asyncio
async def test_cover_route_rejects_blank_title() -> None:
    """Whitespace is not a course title."""
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        pytest.raises(HTTPException) as exc,
    ):
        await generate_course_cover(_cover_body(title="   "), current_user=_user("superadmin"))
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_teacher_cannot_generate_cover() -> None:
    """Teachers are not course authors."""
    with pytest.raises(HTTPException) as exc:
        await generate_course_cover(_cover_body(), current_user=_user("teacher"))
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_cover_route_maps_provider_failure() -> None:
    """A Wan failure becomes a 502, not a traceback."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID, assets=[])
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_course_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch(
            "routers.api.training_course_routes.generate_course_cover_png",
            new=AsyncMock(side_effect=LLMProviderError("down")),
        ),
        pytest.raises(HTTPException) as exc,
    ):
        await generate_course_cover(_cover_body(), current_user=_user("superadmin"))
    assert exc.value.status_code == 502
