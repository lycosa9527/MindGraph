"""Course builder REST: teachers cannot author; seed is listed."""

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from models.domain.auth import User
from routers.api.training_asset_routes import (
    AssetInitBody,
    can_read_training_asset,
    complete_training_asset,
    init_training_asset,
)
from routers.api.training_course_routes import (
    CourseWriteBody,
    list_training_courses,
    remove_training_course,
    update_training_course,
)
from routers.api.training_play_routes import play_course
from services.features.training.courses.constants import (
    DOUBLE_BUBBLE_COURSE_ID,
)
from services.features.training.courses.seed import ensure_double_bubble_seed
from services.features.training.payloads import PlayBody


def _user(role: str, *, user_id: int = 2, org_id: int | None = 10) -> User:
    """Build a lightweight user stand-in."""
    return cast(User, SimpleNamespace(id=user_id, role=role, organization_id=org_id, name=role))


def _rls(db: AsyncMock) -> AsyncMock:
    """Async context manager that yields the given session mock."""
    context = AsyncMock()
    context.__aenter__ = AsyncMock(return_value=db)
    context.__aexit__ = AsyncMock(return_value=None)
    return context


@pytest.mark.asyncio
async def test_teacher_cannot_list_courses() -> None:
    """Teachers are blocked from the course catalog."""
    with pytest.raises(HTTPException) as exc:
        await list_training_courses(locale="zh", current_user=_user("teacher"))
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_init_upload_accepts_filename_without_suffix() -> None:
    """Browser camera/blob files often have no extension."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID)
    db = AsyncMock()
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_asset_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_asset_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch("routers.api.training_asset_routes.save_upload_grant", new=AsyncMock()),
        patch("routers.api.training_asset_routes.create_presigned_put", return_value=None),
    ):
        body = await init_training_asset(
            AssetInitBody(
                course_id=DOUBLE_BUBBLE_COURSE_ID,
                role="slide",
                filename="blob",
                content_type="image/png",
                size_bytes=12,
            ),
            current_user=_user("superadmin", user_id=1),
        )
    assert body["key"].endswith(".png")
    assert "/slides/" in body["key"]


@pytest.mark.asyncio
async def test_init_upload_omits_presign_when_builder_gate_off() -> None:
    """COURSE_BUILDER_LOAD_FROM_COS=false forces multipart through the API."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID)
    db = AsyncMock()
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_asset_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_asset_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch("routers.api.training_asset_routes.save_upload_grant", new=AsyncMock()),
        patch("routers.api.training_asset_routes.config") as mock_config,
        patch("routers.api.training_asset_routes.create_presigned_put") as presign,
    ):
        mock_config.COURSE_BUILDER_LOAD_FROM_COS = False
        body = await init_training_asset(
            AssetInitBody(
                course_id=DOUBLE_BUBBLE_COURSE_ID,
                role="slide",
                filename="slide.png",
                content_type="image/png",
                size_bytes=12,
            ),
            current_user=_user("superadmin", user_id=1),
        )
    presign.assert_not_called()
    assert body["put_url"] is None


@pytest.mark.asyncio
async def test_complete_upload_stores_bytes_and_returns_url() -> None:
    """Complete writes the file through the API and binds it to the course."""
    logical_key = f"courses/{DOUBLE_BUBBLE_COURSE_ID}/slides/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee.png"
    upload = UploadFile(
        filename="slide.png",
        file=BytesIO(b"\x89PNG\r\n\x1a\n"),
        headers=Headers({"content-type": "image/png"}),
    )
    asset = SimpleNamespace(id="asset-1", role="slide", logical_key=logical_key)
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID)
    db = AsyncMock()
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=True),
        patch(
            "routers.api.training_asset_routes.pop_upload_grant",
            new=AsyncMock(
                return_value={
                    "key": logical_key,
                    "course_id": DOUBLE_BUBBLE_COURSE_ID,
                    "content_type": "image/png",
                    "max_bytes": 20 * 1024 * 1024,
                    "role": "slide",
                }
            ),
        ),
        patch("routers.api.training_asset_routes.put_bytes", new=AsyncMock()) as put,
        patch("routers.api.training_asset_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_asset_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch("routers.api.training_asset_routes.add_asset", new=AsyncMock(return_value=asset)),
    ):
        body = await complete_training_asset(
            course_id=DOUBLE_BUBBLE_COURSE_ID,
            role="slide",
            key=logical_key,
            asset_id="asset-1",
            file=upload,
            current_user=_user("superadmin", user_id=1),
        )
    put.assert_awaited()
    assert body["id"] == "asset-1"
    assert body["url"] == f"/api/training/assets/{logical_key}"


@pytest.mark.asyncio
async def test_platform_bd_cannot_init_upload() -> None:
    """Business development hosts class. It does not author the shared catalog."""
    with pytest.raises(HTTPException) as exc:
        await init_training_asset(
            AssetInitBody(
                course_id=DOUBLE_BUBBLE_COURSE_ID,
                role="cover",
                filename="cover.png",
                content_type="image/png",
                size_bytes=12,
            ),
            current_user=_user("platform_bd"),
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_teacher_cannot_init_upload() -> None:
    """Teachers cannot start a COS upload grant."""
    with pytest.raises(HTTPException) as exc:
        await init_training_asset(
            AssetInitBody(
                course_id=DOUBLE_BUBBLE_COURSE_ID,
                role="cover",
                filename="cover.png",
                content_type="image/png",
                size_bytes=12,
            ),
            current_user=_user("teacher"),
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_leader_lists_seeded_double_bubble() -> None:
    """Instructors see the seeded 双气泡图 course from the API."""
    course = SimpleNamespace(
        id=DOUBLE_BUBBLE_COURSE_ID,
        title={"zh": "双气泡图教程", "en": "Double Bubble Map tutorial"},
        description={"zh": "对比辨析两个对象。", "en": "Compare and contrast two topics."},
        status="ready",
        is_system=True,
        cover_asset_id=None,
        assets=[],
        steps=[
            SimpleNamespace(
                id="s1",
                position=0,
                step_type="canvas",
                payload={"diagram_type": "double_bubble_map", "topic_options": []},
            )
        ],
        updated_at=None,
        published=None,
        published_at=None,
        draft_version=0,
    )
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_course_routes.ensure_double_bubble_seed_once",
            new=AsyncMock(),
        ),
        patch("routers.api.training_course_routes.list_courses", new=AsyncMock(return_value=[course])),
    ):
        body = await list_training_courses(locale="zh", current_user=_user("superadmin", user_id=1))
    assert body["items"][0]["id"] == DOUBLE_BUBBLE_COURSE_ID
    assert "双气泡" in body["items"][0]["title"]


@pytest.mark.asyncio
async def test_play_bumps_seq_and_binds_course() -> None:
    """Play binds the course and increments seq."""
    session = {
        "session_id": "sess-1",
        "org_id": 10,
        "instructor_id": 1,
        "state": "live",
        "seq": 2,
        "course_id": None,
        "step_index": 0,
        "step": None,
    }
    updated = {**session, "seq": 3, "course_id": DOUBLE_BUBBLE_COURSE_ID}
    steps = [
        {
            "type": "canvas",
            "diagram_type": "double_bubble_map",
            "topic_options": [{"id": "ice-water", "label": "ice vs water"}],
            "asset_url": None,
            "overlays": [],
        }
    ]
    with (
        patch("routers.api.training_play_routes.can_lead_training", new=AsyncMock(return_value=True)),
        patch("routers.api.training_play_routes.require_owner_active", new=AsyncMock(return_value=session)),
        patch("routers.api.training_play_routes._load_serialized_steps", new=AsyncMock(return_value=steps)),
        patch("routers.api.training_play_routes.bump_and_save", new=AsyncMock(return_value=updated)) as bump,
        patch("routers.api.training_play_routes.notify_training_session_changed", new=AsyncMock()),
    ):
        body = await play_course(
            "sess-1",
            PlayBody(course_id=DOUBLE_BUBBLE_COURSE_ID),
            org_id=10,
            current_user=_user("superadmin", user_id=1),
        )
    assert body["seq"] == 3
    assert body["course_id"] == DOUBLE_BUBBLE_COURSE_ID
    bump.assert_awaited()


@pytest.mark.asyncio
async def test_system_course_can_be_updated() -> None:
    """Seeded 双气泡图教程 is editable by visiting staff."""
    course = SimpleNamespace(
        id=DOUBLE_BUBBLE_COURSE_ID,
        title={"zh": "双气泡图教程", "en": "Double Bubble Map tutorial"},
        description={"zh": "对比辨析两个对象。", "en": "Compare and contrast two topics."},
        status="ready",
        is_system=True,
        cover_asset_id=None,
        assets=[],
        steps=[],
        updated_at=None,
        published=None,
        published_at=None,
        draft_version=0,
    )
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_course_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch("routers.api.training_course_routes.save_course", new=AsyncMock(return_value=course)) as save,
    ):
        body = await update_training_course(
            DOUBLE_BUBBLE_COURSE_ID,
            CourseWriteBody(title={"zh": "改种子课", "en": "Rewrite seed"}),
            current_user=_user("superadmin", user_id=1),
        )
    save.assert_awaited()
    assert body["id"] == DOUBLE_BUBBLE_COURSE_ID
    assert body["is_system"] is True


@pytest.mark.asyncio
async def test_a_stale_tab_cannot_overwrite_a_newer_draft() -> None:
    """A save based on an older draft version is refused instead of replacing newer slides."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID, title={"zh": "课", "en": "Course"}, draft_version=5)
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=course)),
        patch("routers.api.training_course_routes.save_course", new=AsyncMock()) as save,
    ):
        with pytest.raises(HTTPException) as exc:
            await update_training_course(
                DOUBLE_BUBBLE_COURSE_ID,
                CourseWriteBody(steps=[], draft_version=4),
                current_user=_user("expert", user_id=9),
            )
    assert exc.value.status_code == 409
    assert exc.value.detail == "draft_conflict"
    save.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_superadmin_cannot_rename_course() -> None:
    """Experts may save steps. A new title is rejected."""
    course = SimpleNamespace(
        id=DOUBLE_BUBBLE_COURSE_ID,
        title={"zh": "双气泡图教程", "en": "Double Bubble Map tutorial"},
        is_system=True,
    )
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=course)),
        patch("routers.api.training_course_routes.save_course", new=AsyncMock()) as save,
    ):
        with pytest.raises(HTTPException) as exc:
            await update_training_course(
                DOUBLE_BUBBLE_COURSE_ID,
                CourseWriteBody(title={"zh": "改名", "en": "Renamed"}),
                current_user=_user("expert", user_id=9),
            )
    assert exc.value.status_code == 403
    save.assert_not_awaited()


@pytest.mark.asyncio
async def test_system_course_cannot_be_deleted() -> None:
    """Seeded courses stay read-only on DELETE."""
    course = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID, is_system=True)
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch(
            "routers.api.training_course_routes.get_course",
            new=AsyncMock(return_value=course),
        ),
        patch("routers.api.training_course_routes.delete_course", new=AsyncMock()) as delete,
    ):
        with pytest.raises(HTTPException) as exc:
            await remove_training_course(
                DOUBLE_BUBBLE_COURSE_ID,
                current_user=_user("superadmin", user_id=1),
            )
    assert exc.value.status_code == 403
    assert "deleted" in str(exc.value.detail)
    delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_a_class_is_playing_cannot_be_deleted() -> None:
    """Deleting under a live class would pull its slides and files away mid-lesson."""
    course = SimpleNamespace(id="c1", is_system=False, owner_id=1, title={"zh": "课", "en": "Course"})
    db = AsyncMock()
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=course)),
        patch("routers.api.training_course_routes.course_in_live_session", new=AsyncMock(return_value=True)),
        patch("routers.api.training_course_routes.delete_course", new=AsyncMock()) as delete,
        patch("routers.api.training_course_routes.delete_course_folder", new=AsyncMock()) as drop_files,
    ):
        with pytest.raises(HTTPException) as exc:
            await remove_training_course("c1", current_user=_user("superadmin", user_id=1))
    assert exc.value.status_code == 409
    delete.assert_not_awaited()
    drop_files.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_files_are_dropped_after_the_delete_commits() -> None:
    """A failed commit keeps the course and its files together."""
    course = SimpleNamespace(id="c1", is_system=False, owner_id=1, title={"zh": "课", "en": "Course"})
    db = AsyncMock()
    calls: list[str] = []
    db.commit.side_effect = lambda: calls.append("commit")
    with (
        patch("routers.api.training_course_routes.can_lead_any_training", return_value=True),
        patch("routers.api.training_course_routes.system_rls_session", return_value=_rls(db)),
        patch("routers.api.training_course_routes.get_course", new=AsyncMock(return_value=course)),
        patch("routers.api.training_course_routes.course_in_live_session", new=AsyncMock(return_value=False)),
        patch("routers.api.training_course_routes.delete_course", new=AsyncMock()),
        patch(
            "routers.api.training_course_routes.delete_course_folder",
            new=AsyncMock(side_effect=lambda _id: calls.append("files")),
        ),
    ):
        await remove_training_course("c1", current_user=_user("superadmin", user_id=1))
    assert calls == ["commit", "files"]


@pytest.mark.asyncio
async def test_seed_keeps_existing_author_edits() -> None:
    """Re-running the seed must not reset title, steps, or cover."""
    existing = SimpleNamespace(
        id=DOUBLE_BUBBLE_COURSE_ID,
        title={"zh": "已改标题", "en": "Edited title"},
        description={"zh": "已改说明", "en": "Edited desc"},
        status="ready",
        is_system=False,
        steps=[SimpleNamespace(id="edited-step")],
        assets=[SimpleNamespace(id="edited-cover", role="cover")],
        cover_asset_id="edited-cover",
        published={"steps": []},
    )
    result = SimpleNamespace(scalar_one_or_none=lambda: existing)
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)
    with patch("services.features.training.courses.seed.put_bytes", new=AsyncMock()) as put:
        course = await ensure_double_bubble_seed(db)
    assert course is not None
    assert course.title == {"zh": "已改标题", "en": "Edited title"}
    assert course.description == {"zh": "已改说明", "en": "Edited desc"}
    assert course.is_system is True
    assert course.steps == existing.steps
    put.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_leaves_a_concurrent_seed_alone() -> None:
    """When another worker inserted the tutorial first, this one only reads it back."""
    theirs = SimpleNamespace(id=DOUBLE_BUBBLE_COURSE_ID, steps=[], assets=[], cover_asset_id=None)
    missing = SimpleNamespace(scalar_one_or_none=lambda: None)
    found = SimpleNamespace(scalar_one_or_none=lambda: theirs)
    db = AsyncMock()
    db.execute = AsyncMock(side_effect=[missing, missing, found])
    with patch("services.features.training.courses.seed.put_bytes", new=AsyncMock()) as put:
        course = await ensure_double_bubble_seed(db)
    assert course is theirs
    assert not theirs.steps
    put.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_cannot_read_asset_without_live_session() -> None:
    """Teachers need a live or paused session bound to that course."""
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=False),
        patch("routers.api.training_asset_routes.is_org_teacher_target", return_value=True),
        patch("routers.api.training_asset_routes.get_session", new=AsyncMock(return_value=None)),
        patch("routers.api.training_asset_routes.learner_may_read", new=AsyncMock(return_value=False)),
    ):
        allowed = await can_read_training_asset(_user("teacher"), DOUBLE_BUBBLE_COURSE_ID)
    assert allowed is False


@pytest.mark.asyncio
async def test_teacher_cannot_read_asset_for_other_course() -> None:
    """A live session for course A does not unlock course B assets."""
    session = {"state": "live", "course_id": "11111111-1111-4111-8111-111111111111"}
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=False),
        patch("routers.api.training_asset_routes.is_org_teacher_target", return_value=True),
        patch("routers.api.training_asset_routes.get_session", new=AsyncMock(return_value=session)),
        patch("routers.api.training_asset_routes.learner_may_read", new=AsyncMock(return_value=False)),
    ):
        allowed = await can_read_training_asset(_user("teacher"), DOUBLE_BUBBLE_COURSE_ID)
    assert allowed is False


@pytest.mark.asyncio
async def test_teacher_cannot_read_asset_when_session_ended() -> None:
    """Ended sessions stop asset reads for teachers."""
    session = {"state": "ended", "course_id": DOUBLE_BUBBLE_COURSE_ID}
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=False),
        patch("routers.api.training_asset_routes.is_org_teacher_target", return_value=True),
        patch("routers.api.training_asset_routes.get_session", new=AsyncMock(return_value=session)),
        patch("routers.api.training_asset_routes.learner_may_read", new=AsyncMock(return_value=False)),
    ):
        allowed = await can_read_training_asset(_user("teacher"), DOUBLE_BUBBLE_COURSE_ID)
    assert allowed is False


@pytest.mark.asyncio
async def test_teacher_can_read_asset_for_live_course() -> None:
    """Teachers in the org may read assets for the playing course."""
    session = {"state": "live", "course_id": DOUBLE_BUBBLE_COURSE_ID}
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=False),
        patch("routers.api.training_asset_routes.is_org_teacher_target", return_value=True),
        patch("routers.api.training_asset_routes.get_session", new=AsyncMock(return_value=session)),
    ):
        allowed = await can_read_training_asset(_user("teacher"), DOUBLE_BUBBLE_COURSE_ID)
    assert allowed is True


@pytest.mark.asyncio
async def test_any_user_reads_assets_of_a_learner_course() -> None:
    """A required tutorial or menu walkthrough shows its media to ordinary users."""
    with (
        patch("routers.api.training_asset_routes.can_lead_any_training", return_value=False),
        patch("routers.api.training_asset_routes.is_org_teacher_target", return_value=False),
        patch("routers.api.training_asset_routes.learner_may_read", new=AsyncMock(return_value=True)),
    ):
        allowed = await can_read_training_asset(_user("user"), DOUBLE_BUBBLE_COURSE_ID)
    assert allowed is True
