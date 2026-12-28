"""Offline HTTP contracts for private clip drafts, with COS and DB calls intercepted."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.clip_lesson import ClipLesson
from models.domain.registry import User
from routers.features.clip_lessons import routes
from services.features.clip_lessons import drafts

_LESSON_ID = str(uuid4())
_PATH = f"/api/clip-teaching/{_LESSON_ID}/draft"
_SLICE = {"id": str(uuid4()), "title": "讨论", "start_ms": 200, "end_ms": None}
_BODY = {"source_version": 2, "slices": [_SLICE]}


@pytest.fixture(name="actor")
def _actor() -> User:
    return User(id=8, role="teacher", organization_id=3)


@pytest.fixture(name="lesson")
def _lesson() -> ClipLesson:
    return ClipLesson(id=_LESSON_ID, organization_id=3, source_version=2, revision=5, local_video_key="clip.mp4")


@pytest.fixture(name="objects")
def _objects() -> dict[str, bytes]:
    return {}


@pytest_asyncio.fixture(name="api")
async def _api(
    actor: User, lesson: ClipLesson, objects: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    """Require COS access to happen outside the actor's session."""
    db = AsyncMock(spec=AsyncSession)
    in_session = False

    @asynccontextmanager
    async def session(user: User) -> AsyncIterator[AsyncSession]:
        nonlocal in_session
        assert user is actor
        db.scalar.return_value = lesson if actor.organization_id == lesson.organization_id else None
        in_session = True
        try:
            yield db
        finally:
            in_session = False

    def upload(data: bytes, key: str, *, content_type: str, acl: str) -> bool:
        assert not in_session and acl == "private" and content_type == "application/json"
        objects[key] = data
        return True

    def download(key: str, *, max_bytes: int, raise_on_error: bool) -> bytes | None:
        assert not in_session and max_bytes > 0 and raise_on_error
        return objects.get(key)

    monkeypatch.setattr(routes, "actor_rls_session", session)
    monkeypatch.setattr(drafts.cos, "get_object_bytes", download)
    monkeypatch.setattr(drafts.cos, "upload_bytes", upload)
    monkeypatch.setattr(drafts.cos, "get_cos_client", Mock(side_effect=AssertionError("unexpected COS call")))
    app = FastAPI()
    app.include_router(routes.router, prefix="/api/clip-teaching")
    app.dependency_overrides[routes.get_current_user] = lambda: actor
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    db.commit.assert_not_called()
    db.flush.assert_not_called()


@pytest.mark.asyncio
async def test_private_draft_round_trip(
    api: AsyncClient, actor: User, lesson: ClipLesson, objects: dict[str, bytes]
) -> None:
    """Another teacher, a manager, or a replacement source cannot reopen this draft."""
    saved = await api.put(_PATH, json=_BODY)
    assert saved.json() == _BODY
    key = drafts.cos.cos_object_key(f"clip-teaching/outputs/3/{_LESSON_ID}/drafts/8.json")
    assert list(objects) == [key] and json.loads(objects[key]) == _BODY
    opened = await api.get(_PATH, params={"source_version": 2})
    assert opened.json() == _BODY
    assert opened.headers["cache-control"] == saved.headers["cache-control"] == "private, no-store"
    assert lesson.revision == 5 and lesson.finished_revision is None
    actor.id = 9
    for role in ("teacher", "school_admin"):
        actor.role = role
        assert (await api.get(_PATH, params={"source_version": 2, "user_id": 8})).json()["slices"] == []
    actor.id = 8
    lesson.source_version = 3
    assert (await api.get(_PATH, params={"source_version": 3})).json() == {"source_version": 3, "slices": []}
    assert (await api.put(_PATH, json=_BODY)).json()["detail"] == "source_changed"


@pytest.mark.asyncio
async def test_draft_access_before_storage(
    api: AsyncClient, actor: User, lesson: ClipLesson, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The normal lesson visibility and version checks gate both operations."""
    blocked = Mock(side_effect=AssertionError("unauthorized COS access"))
    monkeypatch.setattr(drafts.cos, "get_object_bytes", blocked)
    monkeypatch.setattr(drafts.cos, "upload_bytes", blocked)
    for role, org, version, status in (("student", 3, 2, 403), ("teacher", 4, 2, 404), ("teacher", 3, 1, 409)):
        actor.role, actor.organization_id = role, org
        assert (await api.get(_PATH, params={"source_version": version})).status_code == status
        assert (await api.put(_PATH, json={**_BODY, "source_version": version})).status_code == status
    lesson.local_video_key = None
    assert (await api.put(_PATH, json=_BODY)).json()["detail"] == "video_missing"


@pytest.mark.asyncio
async def test_draft_validation(api: AsyncClient, objects: dict[str, bytes], monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a non-empty, bounded list of unique valid slices can be persisted."""
    monkeypatch.setattr(drafts, "video_meta", AsyncMock(return_value=("ready", 1000)))
    assert (await api.get(_PATH)).status_code == 422
    for change in (
        {"user_id": 9},
        {"source_version": True},
        {"slices": []},
        {"slices": [_SLICE] * 501},
        {"slices": [{**_SLICE, "id": "bad"}]},
    ):
        assert (await api.put(_PATH, json={**_BODY, **change})).status_code == 422
    for slices in (
        [_SLICE, _SLICE],
        [{**_SLICE, "title": " "}],
        [{**_SLICE, "end_ms": 200}],
        [{**_SLICE, "end_ms": 1001}],
    ):
        assert (await api.put(_PATH, json={**_BODY, "slices": slices})).json()["detail"] == "slice_invalid"
    assert not objects


@pytest.mark.asyncio
async def test_draft_failures(api: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """COS outages and corrupt JSON cannot masquerade as an empty or saved draft."""
    monkeypatch.setattr(drafts.cos, "upload_bytes", Mock(return_value=False))
    monkeypatch.setattr(drafts.cos, "get_object_bytes", Mock(side_effect=[OSError(), b"bad json"]))
    assert (await api.put(_PATH, json=_BODY)).status_code == 503
    assert (await api.get(_PATH, params={"source_version": 2})).status_code == 503
    assert (await api.get(_PATH, params={"source_version": 2})).status_code == 502
