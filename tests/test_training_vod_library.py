"""Course-author video library: school for new folders, and the upload signature."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from models.domain.auth import User
from models.domain.vod import VodFolder
from routers.api.training_library_routes import TrainingFolderBody, training_vod_folder
from services.features.training.vod_library import (
    TrainingVodError,
    author_write_org,
    upload_context_matches,
)


class _SessionBox:
    """Async context manager around one mock session."""

    def __init__(self, session: AsyncMock) -> None:
        self.session = session

    async def __aenter__(self) -> AsyncMock:
        return self.session

    async def __aexit__(self, *_args: object) -> bool:
        return False


@pytest.mark.asyncio
async def test_author_write_org_uses_the_account_school() -> None:
    """An expert with a school adds folders there."""
    user = SimpleNamespace(id=3, role="expert", organization_id=9)
    assert await author_write_org(user) == 9


@pytest.mark.asyncio
async def test_author_write_org_rejects_a_teacher() -> None:
    """School teachers browse courses. They do not fill the video library."""
    user = SimpleNamespace(id=1, role="teacher", organization_id=2)
    with pytest.raises(TrainingVodError) as caught:
        await author_write_org(user)
    assert caught.value.http_status == 403


@pytest.mark.asyncio
async def test_author_write_org_rejects_platform_bd() -> None:
    """Business development can host a class. The video library stays with authors."""
    user = SimpleNamespace(id=4, role="platform_bd", organization_id=9)
    with pytest.raises(TrainingVodError) as caught:
        await author_write_org(user)
    assert caught.value.http_status == 403


def test_upload_context_matches_the_signed_school() -> None:
    """A signature for one school cannot register a video in another."""
    context = "org:9:user:3:media:abc"
    assert upload_context_matches(context, 9, 3) is True
    assert upload_context_matches(context, 4, 3) is False


@pytest.mark.asyncio
async def test_training_folder_route_commits() -> None:
    """Creating a folder from the course builder commits the system session."""
    now = datetime.now(UTC)
    folder = VodFolder(
        id="3f94bec2-becf-4707-9cdf-3aeb1b85493e",
        organization_id=9,
        name="小剧场",
        created_at=now,
        updated_at=now,
    )
    session = AsyncMock()
    user = cast(User, SimpleNamespace(id=3))
    with (
        patch(
            "routers.api.training_library_routes.system_rls_session",
            return_value=_SessionBox(session),
        ),
        patch(
            "routers.api.training_library_routes.create_author_folder",
            AsyncMock(return_value=folder),
        ),
    ):
        payload = await training_vod_folder(TrainingFolderBody(name="小剧场"), user)
    assert payload["name"] == "小剧场"
    assert payload["organization_id"] == 9
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_training_folder_route_skips_commit_on_failure() -> None:
    """A rejected folder name leaves the session uncommitted."""
    session = AsyncMock()
    user = cast(User, SimpleNamespace(id=3))
    with (
        patch(
            "routers.api.training_library_routes.system_rls_session",
            return_value=_SessionBox(session),
        ),
        patch(
            "routers.api.training_library_routes.create_author_folder",
            AsyncMock(side_effect=TrainingVodError("folder_exists", http_status=409)),
        ),
    ):
        with pytest.raises(HTTPException) as caught:
            await training_vod_folder(TrainingFolderBody(name="小剧场"), user)
    assert caught.value.status_code == 409
    session.commit.assert_not_awaited()
