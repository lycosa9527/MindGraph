"""Offline HTTP contracts for the clip-teaching router, with no server or cloud calls."""

from collections.abc import AsyncIterator
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call
from uuid import UUID

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.registry import Base, User
from routers.features.clip_lessons import routes
from services.features.clip_lessons import analysis, analysis_providers, storage

_URL = "/api/clip-teaching"


@pytest.fixture(name="actor")
def _actor() -> User:
    return User(id=1, role="school_admin", organization_id=1)


@pytest_asyncio.fixture(name="api")
async def _api(actor: User, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """Use an in-memory session; real locks and policies are covered in the PostgreSQL test."""
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        driver.create_function("hashtextextended", 2, lambda _key, _seed: 1)
        driver.create_function("pg_advisory_xact_lock", 1, lambda _key: 1)
        driver.create_function("pg_advisory_xact_lock_shared", 1, lambda _key: 1)
        connection.exec_driver_sql("CREATE TABLE users (id integer PRIMARY KEY, name text)")
        connection.exec_driver_sql("INSERT INTO users VALUES (1, 'Admin'), (2, 'Teacher')")
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("clip_lesson")]
        Base.metadata.create_all(connection, tables=tables)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: False)
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")
    app = FastAPI()
    app.include_router(routes.router, prefix="/api/clip-teaching")
    app.dependency_overrides[routes.get_current_user] = lambda: actor
    async with AsyncSession(expire_on_commit=False) as db:
        db.sync_session.bind = engine
        monkeypatch.setattr(routes, "actor_rls_session", lambda _actor: nullcontext(db))
        monkeypatch.setattr(analysis, "system_rls_session", lambda: nullcontext(db))
        monkeypatch.setattr(analysis, "scoped_rls_context", lambda *_args: nullcontext(db))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client
    engine.dispose()


@pytest.mark.asyncio
async def test_clip_library_and_edits(api: AsyncClient, actor: User) -> None:
    """Check query parameters, serialized summaries, stale saves, and source-pinned playback."""
    assert (await api.get(_URL)).json() == {"items": [], "can_manage": True}
    lesson = (await api.post(_URL, json={"title": "Lesson"})).json()
    path = f"{_URL}/{lesson['id']}"
    assert lesson["revision"] == 1 and lesson["source_version"] == 0 and lesson["slices"] == []
    files = {"upload": ("recording.mp4", b"recording", "video/mp4")}
    detail = (await api.post(f"{path}/video?revision=1", files=files)).json()
    assert detail["revision"] == 2 and detail["source_version"] == 1
    first = detail["slices"][0]
    assert str(UUID(first["id"])) == first["id"] and first["start_ms"] == 0 and first["end_ms"] is None
    assert (await api.get(_URL)).json()["items"][0]["sequence_duration_ms"] is None
    draft = {"revision": 2, "title": "Edited", "slices": [{**first, "end_ms": 2000}]}
    saved = (await api.put(f"{path}/sequence", json=draft)).json()
    assert saved["revision"] == 3 and saved["slices"] == draft["slices"]
    assert saved["can_manage"] and saved["title"] == "Edited"
    for response in (
        await api.put(f"{path}/sequence", json=draft),
        await api.post(f"{path}/video?revision=2", files=files),
        await api.post(f"{path}/media?revision=2", json={"file_id": "vod"}),
    ):
        assert response.status_code == 409 and response.json()["detail"] == "revision_conflict"
    assert (await api.post(f"{path}/video", files=files)).status_code == 422
    assert (await api.post(f"{path}/media", json={"file_id": "vod"})).status_code == 422
    actor.role = "teacher"
    library = (await api.get(_URL)).json()
    card = library["items"][0]
    assert not library["can_manage"] and not card["can_manage"] and card["is_owner"]
    assert card["slice_count"] == 1 and card["discussion_count"] == 0 and card["sequence_duration_ms"] == 2000
    assert (await api.put(f"{path}/sequence", json=draft)).status_code == 403
    url = (await api.get(f"{path}/play?source_version=1")).json()["url"]
    assert (await api.get(url)).content == b"recording"
    actor.role = "school_admin"
    await api.post(f"{path}/video?revision=3", files=files)
    assert (await api.get(url)).status_code == 409
    actor.role = "student"
    for target in (_URL, path, f"{path}/video", f"{path}/deck/preview", f"{path}/comments", f"{path}/play"):
        assert (await api.get(target)).status_code == 403


@pytest.mark.asyncio
async def test_draft_speech_scan(api: AsyncClient, actor: User, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only authorized, version-matching requests can scan; a scan never publishes a cut."""
    lesson = (await api.post(_URL, json={"title": "Lesson"})).json()
    path = f"{_URL}/{lesson['id']}"
    target = f"{path}/ai-cut"
    assert (await api.post(target, params={"source_version": 0})).status_code == 409
    await api.post(f"{path}/video?revision=1", files={"upload": ("clip.mp4", b"video")})
    events = Mock(return_value=iter(['{"scanned_ms":0}\n', '{"has_speech":false,"gaps":[],"source_version":1}\n']))
    monkeypatch.setattr(routes, "scan_events", events)
    waveform = Mock(return_value=iter(['{"step_ms":16,"peaks":"AA==","complete":true}\n']))
    monkeypatch.setattr(routes, "waveform_events", waveform)
    wave_url = f"{path}/waveform?source_version=1"
    actor.role = "student"
    assert (await api.post(target, params={"source_version": 1})).status_code == 403
    assert (await api.get(wave_url)).status_code == 403
    actor.role = "teacher"
    actor.organization_id = 2
    assert (await api.post(target, params={"source_version": 1})).status_code == 404
    assert (await api.get(wave_url)).status_code == 404
    actor.organization_id = 1
    assert (await api.post(target, params={"source_version": 0})).status_code == 409
    assert (await api.get(f"{path}/waveform?source_version=0")).status_code == 409
    waveform.assert_not_called()
    peaks = await api.get(wave_url)
    assert peaks.status_code == 200 and peaks.json()["peaks"] == "AA=="
    assert peaks.headers["cache-control"] == "private, no-store"
    waveform.assert_called_once()
    events.assert_not_called()
    response = await api.post(target, params={"source_version": 1})
    assert response.status_code == 200 and response.headers["content-type"] == "application/x-ndjson"
    assert len(response.text.splitlines()) == 2
    events.assert_called_once()
    detail = (await api.get(path)).json()
    assert detail["revision"] == 2 and not detail["editing_finished"]


@pytest.mark.asyncio
async def test_clip_observation_and_reply(api: AsyncClient, actor: User, monkeypatch: pytest.MonkeyPatch) -> None:
    """A mark-only root serializes flat anchors; a reply always has empty metadata."""
    lesson = (await api.post(_URL, json={"title": "Lesson"})).json()
    path = f"{_URL}/{lesson['id']}"
    uploaded = await api.post(f"{path}/video?revision=1", files={"upload": ("clip.mp4", b"video")})
    actor.id = 2
    actor.role = "teacher"
    target = f"{path}/comments"
    mark = {"kind": "pin", "x": 0.5, "y": 1, "x2": 0, "y2": 0}
    draft = {"slice_id": uploaded.json()["slices"][0]["id"], "source_version": 1, "start_ms": 0, "marks": [mark]}
    blocked = await api.post(target, json=draft)
    assert blocked.status_code == 409 and blocked.json()["detail"] == "editing_not_finished"
    assert uploaded.json()["editing_finished"] is False
    monkeypatch.setattr(routes, "run_analysis", AsyncMock())
    finished = await api.post(f"{path}/analysis", json={"source_version": 1, "revision": 2})
    assert finished.json()["editing_finished"] and (await api.get(path)).json()["editing_finished"]
    note = (await api.post(target, json=draft)).json()["items"][0]
    assert all(note[key] == value for key, value in draft.items())
    assert note["end_ms"] is None and note["can_delete"] and note["tags"] == [] and note["body"] == ""
    reply = {"body": "Reply", "parent_id": note["id"]}
    assert (await api.post(target, json={**draft, **reply})).status_code == 400
    assert (await api.post(target, json={**draft, "marks": [{**mark, "y": 2}]})).status_code == 422
    nested = (await api.post(target, json=reply)).json()["items"][0]["replies"][0]
    assert nested["tags"] == nested["marks"] == [] and nested["slice_id"] is None
    assert (await api.post(target, json={**reply, "parent_id": nested["id"]})).status_code == 400
    assert (await api.delete(f"{target}/{note['id']}")).json() == {"items": []}


@pytest.mark.asyncio
async def test_clip_analysis_explicit_retries(api: AsyncClient, actor: User, monkeypatch: pytest.MonkeyPatch) -> None:
    """Paid work requires an authorized POST. Retries resume the last successful stage."""
    submit = Mock(return_value="task-1")
    cues = [{"start_ms": 1250, "end_ms": 1870, "text": "同学们，猜一下。"}]
    collect = AsyncMock(side_effect=[TimeoutError(), cues])
    chat = AsyncMock(side_effect=[ValueError(), '{"activities":[{"cue":0,"title":"导入","summary":"猜想"}]}'])
    monkeypatch.setattr(analysis, "staged_audio", lambda *_args: nullcontext("audio-url"))
    monkeypatch.setattr(analysis_providers, "submit_audio", submit)
    monkeypatch.setattr(analysis_providers, "collect_audio", collect)
    monkeypatch.setattr(analysis_providers.llm_service, "chat", chat)
    lesson = (await api.post(_URL, json={"title": "Lesson"})).json()
    path = f"{_URL}/{lesson['id']}"
    target = f"{path}/analysis"
    assert (await api.post(target, json={"source_version": 0, "revision": 1})).status_code == 409
    files = {"upload": ("recording.mp4", b"recording", "video/mp4")}
    await api.post(f"{path}/video?revision=1", files=files)
    body = {"source_version": 1, "revision": 2}
    actor.role = "student"
    assert (await api.get(target)).status_code == (await api.post(target, json=body)).status_code == 403
    actor.role, actor.id, actor.organization_id = "teacher", 2, 2
    assert (await api.get(target)).status_code == (await api.post(target, json=body)).status_code == 404
    actor.organization_id = 1
    for invalid in (
        {},
        {"source_version": 1},
        {"revision": 2},
        {**body, "source_version": True},
        {**body, "revision": "2"},
        {**body, "slices": []},
    ):
        assert (await api.post(target, json=invalid)).status_code == 422
    assert (await api.post(target, json={**body, "source_version": 2})).status_code == 409
    assert (await api.post(target, json={**body, "revision": 1})).json()["detail"] == "revision_conflict"
    idle = {**body, "editing_finished": False, "timebase": "sequence", "status": "idle", "cues": [], "activities": []}
    assert (await api.get(target)).json() == idle
    assert not (await api.get(path)).json()["editing_finished"]
    submit.assert_not_called()
    chat.assert_not_awaited()
    running = {**idle, "editing_finished": True, "status": "processing"}
    assert (await api.post(target, json=body)).json() == {**running, "stage": "extracting"}
    assert (await api.get(target)).json() == {**running, "status": "failed"}
    assert (await api.post(target, json=body)).json() == {**running, "stage": "transcribing"}
    partial = {**running, "status": "failed", "cues": cues}
    assert (await api.get(target)).json() == partial
    assert (await api.post(target, json=body)).json() == {**partial, "status": "processing", "stage": "activities"}
    ready = {**partial, "status": "ready", "activities": [{"start_ms": 1250, "title": "导入", "summary": "猜想"}]}
    assert (await api.get(target)).json() == (await api.post(target, json=body)).json() == ready
    submit.assert_called_once_with("audio-url")
    assert collect.await_args_list == [call("task-1"), call("task-1")]
    assert chat.await_count == 2 and chat.await_args is not None
    assert chat.await_args.kwargs["user_id"] == 2
    assert chat.await_args.kwargs["organization_id"] == 1 and "同学们" in chat.await_args.kwargs["prompt"]
    actor.role = "school_admin"
    assert (await api.get(path)).json()["revision"] == 2
    renamed = (await api.patch(path, json={"title": "Renamed"})).json()
    assert renamed["editing_finished"] and (await api.get(target)).json() == {**ready, "revision": 3}
    await api.put(f"{path}/trim", json={"trim_start_ms": 1500})
    assert (await api.get(target)).json() == {**idle, "revision": 4}
    await api.post(f"{path}/video?revision=4", files=files)
    assert (await api.get(target)).json() == {**idle, "source_version": 2, "revision": 5}
    assert (await api.post(target, json=body)).json()["detail"] == "source_changed"


@pytest.mark.asyncio
async def test_finish_saved_cut_only(api: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """No provider can be scheduled from an empty sequence or pending client edits."""
    worker = AsyncMock()
    monkeypatch.setattr(routes, "run_analysis", worker)
    lesson = (await api.post(_URL, json={"title": "Lesson"})).json()
    path = f"{_URL}/{lesson['id']}"
    uploaded = await api.post(f"{path}/video?revision=1", files={"upload": ("clip.mp4", b"video")})
    sliced = {**uploaded.json()["slices"][0], "start_ms": 1000, "end_ms": 3500}
    draft = {"title": "Cut", "slices": [], "revision": 2}
    await api.put(f"{path}/sequence", json=draft)
    assert (await api.post(f"{path}/comments", json={"body": "Untimed"})).status_code == 200
    body = {"source_version": 1, "revision": 3}
    denied = await api.post(f"{path}/analysis", json=body)
    assert denied.status_code == 409 and denied.json()["detail"] == "sequence_empty"
    worker.assert_not_awaited()
    draft.update(slices=[sliced], revision=3)
    await api.put(f"{path}/sequence", json=draft)
    await api.post(f"{path}/analysis", json={**body, "revision": 4})
    worker.assert_awaited_once()
    assert worker.await_args and worker.await_args.args[0].ranges == ((1000, 3500),)
    draft.update(slices=[{**sliced, "title": "renamed"}], revision=4)
    assert (await api.put(f"{path}/sequence", json=draft)).json()["editing_finished"]
    draft.update(slices=[{**sliced, "start_ms": 2500}], revision=5)
    assert not (await api.put(f"{path}/sequence", json=draft)).json()["editing_finished"]
