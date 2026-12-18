"""Migration, access control and edit races in a disposable PostgreSQL cluster."""

from __future__ import annotations

import asyncio
import os
import runpy
import shutil
import subprocess
import sys
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from alembic.migration import MigrationContext
from alembic.operations import Operations
from models.domain.registry import (
    Base,
    ClipLesson,
    ClipLessonAnalysis,
    ClipLessonComment,
    ClipLessonSlice,
    User,
    VodMedia,
)
from services.features.clip_lessons import analysis, comments, deck, lessons, storage
from services.features.clip_lessons.catalog import org_lesson_id, shared_video_key
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.rules import ChapterDraft, CommentBody, FrameMark, SequenceBody, SliceInput
from services.features.vod import catalog
from utils.db import rls_context
from utils.db.session_open import actor_rls_session, system_rls_session
from utils.db_rls.functions_sql import rls_functions_upgrade_statements

_ROOT = Path(__file__).resolve().parents[1]
_LEGACY = "88888888-8888-4088-8888-888888888888"
_ADMIN = User(id=1, role="school_admin", organization_id=1)
_AUTHOR = User(id=2, role="teacher", organization_id=1)
_REVIEWER = User(id=3, role="teacher", organization_id=1)
_OUTSIDER = User(id=4, role="school_admin", organization_id=2)
_STUDENT = User(id=5, role="student", organization_id=1)


def _migrate(name: str, action: str = "upgrade") -> None:
    runpy.run_path(str(_ROOT / f"alembic/versions/rev_{name}.py"))[action]()


def _schema(connection: Connection) -> None:
    """Start at the actual old schema, with a trimmed clip and an open-ended one."""
    assert not connection.scalar(text("SELECT to_regclass('users')"))
    connection.execute(text("CREATE TABLE learning_classes (id integer PRIMARY KEY)"))
    names = ["users", "organizations", "vod_folders", "vod_media"]
    Base.metadata.create_all(connection, tables=[Base.metadata.tables[name] for name in names])
    connection.execute(
        Base.metadata.tables["organizations"].insert(),
        [{"id": idx, "name": f"school {idx}", "code": str(idx)} for idx in (1, 2)],
    )
    connection.execute(
        Base.metadata.tables["users"].insert(),
        [
            {
                "id": user.id,
                "organization_id": user.organization_id,
                "role": user.role,
                "email": f"user{user.id}@example.org",
                "password_hash": "unused",
                "name": f"User {user.id}",
            }
            for user in (_ADMIN, _AUTHOR, _REVIEWER, _OUTSIDER, _STUDENT)
        ],
    )
    for statement in rls_functions_upgrade_statements()[:5]:
        connection.exec_driver_sql(statement)
    with Operations.context(MigrationContext.configure(connection)):
        _migrate("0173_clip_lessons")
        _migrate("0174_clip_lesson_local_video")
        connection.execute(
            text(
                "INSERT INTO clip_lessons (id, organization_id, owner_id, title, trim_start_ms, trim_end_ms, "
                "local_video_key, deck_key) VALUES (:id, 1, 2, 'legacy', 100, 900, 'video.mp4', 'deck.pptx'), "
                "('open', 1, 2, 'untrimmed', 0, NULL, 'video.mp4', NULL), ('empty', 2, 4, 'empty', 0, NULL, NULL, NULL)"
            ),
            {"id": _LEGACY},
        )
        connection.execute(
            text(
                "INSERT INTO clip_lesson_chapters (id, lesson_id, title, start_ms) VALUES "
                "('first', :id, 'first', 200), ('last', :id, 'last', 600), ('only', 'open', 'intro', 0)"
            ),
            {"id": _LEGACY},
        )
        connection.execute(
            text("INSERT INTO clip_lesson_comments (lesson_id, user_id, body) VALUES (:id, 3, 'discussion')"),
            {"id": _LEGACY},
        )
        _migrate("0205_clip_lesson_sequences")
        _migrate("0205_clip_lesson_sequences", "downgrade")
        _migrate("0205_clip_lesson_sequences")
        _migrate("0205_clip_lesson_sequences")
        _migrate("0206_clip_lesson_analyses")
        _migrate("0206_clip_lesson_analyses", "downgrade")
        _migrate("0206_clip_lesson_analyses")
        _migrate("0206_clip_lesson_analyses")
        connection.execute(
            text(
                "INSERT INTO clip_lesson_comments (lesson_id, user_id, body, source_version, start_ms, slice_id) "
                "SELECT lesson_id, 3, 'saved observation', 1, 100, id FROM clip_lesson_slices WHERE lesson_id = 'open'"
            )
        )
        _migrate("0207_clip_lesson_completion")
        _migrate("0207_clip_lesson_completion", "downgrade")
        _migrate("0207_clip_lesson_completion")
        _migrate("0207_clip_lesson_completion")
    assert connection.execute(
        text("SELECT id, finished_revision FROM clip_lessons WHERE finished_revision IS NOT NULL")
    ).all() == [("open", 1)]
    assert (
        connection.scalar(text("SELECT body FROM clip_lesson_comments WHERE lesson_id = 'open'")) == "saved observation"
    )
    assert connection.execute(
        text("SELECT title, start_ms, end_ms FROM clip_lesson_slices ORDER BY lesson_id, position")
    ).all() == [("legacy", 100, 200), ("first", 200, 600), ("last", 600, 900), ("intro", 0, None)]
    connection.execute(text("CREATE ROLE clip_actor"))
    connection.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO clip_actor"))
    connection.execute(text("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO clip_actor"))
    connection.execute(text("ALTER TABLE vod_media ENABLE ROW LEVEL SECURITY"))
    connection.execute(text("CREATE POLICY catalog_system ON vod_media USING (rls_is_system_mode())"))


def _actor_context(session: Session, _transaction: object, connection: Connection) -> None:
    """Never test policies as the cluster superuser."""
    connection.execute(text("SET LOCAL ROLE clip_actor"))
    rls_context.apply_rls_context_sync(connection, rls_context.resolve_rls_context_for_session(session))


async def _check_visibility() -> None:
    for actor in (_STUDENT, _OUTSIDER):
        async with actor_rls_session(actor) as db:
            assert await db.get(ClipLesson, _LEGACY) is None
            assert not await db.scalar(select(ClipLessonSlice.id).where(ClipLessonSlice.lesson_id == _LEGACY))
            assert not await db.scalar(select(ClipLessonComment.id).where(ClipLessonComment.lesson_id == _LEGACY))
            with pytest.raises(ClipLessonError) as error:
                await lessons.get_lesson_detail(db, actor, _LEGACY)
            assert error.value.http_status == (403 if actor is _STUDENT else 404)
    async with actor_rls_session(_AUTHOR) as db:
        detail = await lessons.get_lesson_detail(db, _AUTHOR, _LEGACY)
        assert detail["is_owner"] and not detail["can_manage"] and detail["has_deck"]
        assert detail["revision"] == detail["source_version"] == 1
        item = (await comments.list_comments(db, _AUTHOR, _LEGACY))[0]
        assert item["tags"] == item["marks"] == [] and item["slice_id"] is None and not item["can_delete"]
        assert not await db.scalar(text("UPDATE clip_lessons SET title = 'x' RETURNING id"))
        assert not await db.scalar(text("DELETE FROM clip_lesson_slices RETURNING id"))
        assert not await db.scalar(text("UPDATE clip_lesson_comments SET is_deleted = true RETURNING id"))
        for operation in (
            lessons.create_lesson(db, _AUTHOR, "new"),
            lessons.rename_lesson(db, _AUTHOR, _LEGACY, "rename"),
            lessons.delete_lesson(db, _AUTHOR, _LEGACY),
            lessons.set_trim(db, _AUTHOR, _LEGACY, 0, None),
            lessons.replace_chapters(db, _AUTHOR, _LEGACY, []),
            lessons.sign_video_upload(db, _AUTHOR, _LEGACY),
            lessons.attach_video(db, _AUTHOR, _LEGACY, "file", "ctx", 1),
            lessons.store_local_video(db, _AUTHOR, _LEGACY, "clip.mp4", b"video", 1),
            lessons.save_sequence(db, _AUTHOR, _LEGACY, SequenceBody(title="edit", revision=1, slices=[])),
            deck.store_deck(db, _AUTHOR, _LEGACY, b"pptx"),
            comments.delete_comment(db, _AUTHOR, _LEGACY, 1),
        ):
            with pytest.raises(ClipLessonError, match="forbidden"):
                await operation
    async with actor_rls_session(_ADMIN) as db:
        detail = await lessons.set_trim(db, _ADMIN, _LEGACY, 120, 850)
        assert detail["can_manage"] and not detail["is_owner"] and detail["revision"] == 2
        detail = await lessons.replace_chapters(db, _ADMIN, _LEGACY, [ChapterDraft("chapter", 300)])
        assert detail["revision"] == 3 and detail["owner_id"] == _AUTHOR.id
        assert [(s.start_ms, s.end_ms) for s in await lessons.load_slices(db, _LEGACY)] == [(120, 300), (300, 850)]


async def _upload() -> tuple[str, UUID]:
    async with actor_rls_session(_ADMIN) as db:
        detail = await lessons.create_lesson(db, _ADMIN, "Recording")
        assert detail["source_version"] == 0 and detail["slices"] == [] and detail["can_manage"]
        lesson_id = str(detail["id"])
        detail = await lessons.store_local_video(db, _ADMIN, lesson_id, "clip.mp4", b"old", 1)
        assert detail["revision"] == 2 and detail["source_version"] == 1
        original = (await lessons.load_slices(db, lesson_id))[0]
        assert original.start_ms == 0 and original.end_ms is None
        return lesson_id, UUID(original.id)


async def _analysis_race(lesson_id: str) -> analysis.AnalysisJob:
    """Concurrent reviewers share a claim. A new owner fences out a crashed worker."""

    async def claim(actor: User) -> analysis.AnalysisJob | None:
        async with actor_rls_session(actor) as db:
            result, job = await analysis.start_analysis(db, actor, lesson_id, 1, 2)
            assert result["status"] == "processing"
            assert result["editing_finished"] and result["revision"] == 2
            assert not await db.scalar(select(ClipLessonAnalysis.recording))
            assert not await db.scalar(text("UPDATE clip_lessons SET title = 'x' RETURNING id"))
            return job

    claims = await asyncio.gather(claim(_AUTHOR), claim(_REVIEWER))
    (original,) = [job for job in claims if job]
    async with system_rls_session() as db:
        row = await db.get(ClipLessonAnalysis, original.recording)
        assert row and row.lesson_id == lesson_id
        row.task_id = "already-submitted"
        row.lease_until = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
    async with actor_rls_session(_AUTHOR) as db:
        assert (await analysis.read_analysis(db, _AUTHOR, lesson_id))["status"] == "failed"
    replacement = await claim(_REVIEWER)
    assert replacement and replacement.task_id == "already-submitted"
    with patch.object(analysis, "staged_audio") as stage:
        await analysis.run_analysis(original)
        stage.assert_not_called()
    return replacement


async def _analysis_during_edit() -> None:
    """An in-flight transcript cannot commit after a cut changes, even if later restored."""
    lesson_id, _ = await _upload()
    async with actor_rls_session(_REVIEWER) as db:
        _, original = await analysis.start_analysis(db, _REVIEWER, lesson_id, 1, 2)
        assert original

    async def edit_while_polling(task_id: str) -> list[dict[str, int | str]]:
        assert task_id == "submitted"
        async with actor_rls_session(_ADMIN) as db:
            await lessons.set_trim(db, _ADMIN, lesson_id, 50, 500)
            await lessons.set_trim(db, _ADMIN, lesson_id, 0, None)
        async with actor_rls_session(_REVIEWER) as db:
            with pytest.raises(ClipLessonError, match="revision_conflict"):
                await analysis.start_analysis(db, _REVIEWER, lesson_id, 1, 2)
            assert (await analysis.read_analysis(db, _REVIEWER, lesson_id))["status"] == "idle"
            result, resumed = await analysis.start_analysis(db, _REVIEWER, lesson_id, 1, 4)
            assert result["stage"] == "transcribing" and resumed and resumed.task_id == task_id
        return [{"start_ms": 0, "end_ms": 100, "text": "stale"}]

    with (
        patch.object(analysis, "staged_audio", return_value=nullcontext("audio-url")),
        patch.object(analysis.providers, "submit_audio", return_value="submitted"),
        patch.object(analysis.providers, "collect_audio", edit_while_polling),
        patch.object(analysis.providers, "teaching_activities") as chapters,
    ):
        await analysis.run_analysis(original)
        chapters.assert_not_awaited()
    async with actor_rls_session(_REVIEWER) as db:
        result = await analysis.read_analysis(db, _REVIEWER, lesson_id)
        assert result["cues"] == [] and result["stage"] == "transcribing" and result["revision"] == 4


async def _shared_analysis() -> None:
    """Only deterministic mirrors of the same catalog object deduplicate across schools."""
    catalog_id = str(uuid4())
    key = shared_video_key(catalog_id)
    first = org_lesson_id(1, catalog_id)
    second = org_lesson_id(2, catalog_id)
    async with system_rls_session() as db:
        for lesson_id, actor in ((first, _ADMIN), (second, _OUTSIDER)):
            db.add(
                ClipLesson(
                    id=lesson_id,
                    organization_id=actor.organization_id,
                    owner_id=actor.id,
                    source_version=1,
                    title="shared",
                    local_video_key=key,
                )
            )
            db.add(ClipLessonSlice(lesson_id=lesson_id, position=0, title="shared", start_ms=0))
        await db.commit()
    with (
        patch.object(storage, "cos_credentials_configured", lambda: True),
        patch.object(analysis.cos, "upload_bytes", return_value=True),
    ):
        async with actor_rls_session(_AUTHOR) as db:
            _, job = await analysis.start_analysis(db, _AUTHOR, first, 1, 1)
            assert job and job.ranges == ((0, None),)
        async with actor_rls_session(_OUTSIDER) as db:
            assert (await analysis.read_analysis(db, _OUTSIDER, second))["status"] == "idle"
            result, duplicate = await analysis.start_analysis(db, _OUTSIDER, second, 1, 1)
            assert result["status"] == "processing" and duplicate is None
            with pytest.raises(ClipLessonError, match="not_found"):
                await analysis.start_analysis(db, _OUTSIDER, first, 1, 1)
        cues = [{"start_ms": 20, "end_ms": 110, "text": "开始"}]
        activities = [{"start_ms": 20, "title": "导入", "summary": "开始"}]
        with (
            patch.object(analysis, "staged_audio", return_value=nullcontext("audio-url")),
            patch.object(analysis.providers, "submit_audio", return_value="accepted") as submit,
            patch.object(analysis.providers, "collect_audio", return_value=cues),
            patch.object(analysis.providers, "teaching_activities", return_value=activities) as chapters,
        ):
            await asyncio.gather(analysis.run_analysis(job), analysis.run_analysis(job))
            submit.assert_called_once_with("audio-url")
            chapters.assert_awaited_once_with(cues, _AUTHOR.id, _AUTHOR.organization_id)
        async with actor_rls_session(_OUTSIDER) as db:
            result, duplicate = await analysis.start_analysis(db, _OUTSIDER, second, 1, 1)
            assert result["status"] == "ready" and result["timebase"] == "sequence"
            assert result["cues"] == cues and result["activities"] == activities
            assert duplicate is None
            changed = await lessons.set_trim(db, _OUTSIDER, second, 100, 500)
            assert not changed["editing_finished"]
            result, edited = await analysis.start_analysis(db, _OUTSIDER, second, 1, 2)
            assert edited and edited.recording != job.recording and edited.ranges == ((100, 500),)
            assert result["cues"] == [] and result["status"] == "processing"
        async with actor_rls_session(_AUTHOR) as db:
            assert (await analysis.read_analysis(db, _AUTHOR, first))["status"] == "ready"


async def _post_observations(lesson_id: str, sid: UUID) -> None:
    async with actor_rls_session(_REVIEWER) as db:
        mark = FrameMark(kind="arrow", x=0.1, y=0.2, x2=0.3, y2=0.4)
        for start, end in ((100, 500), (400, 600), (500, None), (800, 900)):
            draft = CommentBody(
                slice_id=sid,
                source_version=1,
                start_ms=start,
                end_ms=end,
                tags=["等待时间", " 等待时间 "],
                marks=[mark],
            )
            item = (await comments.add_comment(db, _REVIEWER, lesson_id, draft))[0]
            assert item["tags"] == ["等待时间"] and item["marks"] == [mark.model_dump()]
            assert item["can_delete"] and item["body"] == ""
        root = (await comments.list_comments(db, _REVIEWER, lesson_id))[0]
        reply = CommentBody(parent_id=int(str(root["id"])), body="reply")
        thread = (await comments.add_comment(db, _REVIEWER, lesson_id, reply))[0]
        assert thread["replies"] and thread["id"] == root["id"]
        for invalid in (
            CommentBody(body="stale", slice_id=sid, start_ms=0, source_version=2),
            CommentBody(body="missing", slice_id=uuid4(), start_ms=0, source_version=1),
            CommentBody(body="wrong", slice_id=sid, start_ms=0, end_ms=0, source_version=1),
        ):
            with pytest.raises(ClipLessonError):
                await comments.add_comment(db, _REVIEWER, lesson_id, invalid)


async def _split_and_reorder(lesson_id: str, sid: UUID) -> None:
    left = SliceInput(id=sid, title="left", start_ms=0, end_ms=500)
    middle = SliceInput(id=uuid4(), title="middle", start_ms=500, end_ms=800, split_from=sid)
    right = SliceInput(id=uuid4(), title="right", start_ms=800, end_ms=1000, split_from=sid)
    copy = SliceInput(id=uuid4(), title="copy", start_ms=500, end_ms=800)
    draft = SequenceBody(title="new", revision=2, slices=[right, copy, left, middle])

    async def save() -> str:
        async with actor_rls_session(_ADMIN) as db:
            try:
                result = await lessons.save_sequence(db, _ADMIN, lesson_id, draft)
            except ClipLessonError as exc:
                assert exc.http_status == 409
                return exc.code
            assert result["revision"] == 3 and not result["editing_finished"]
            return "ok"

    assert sorted(await asyncio.gather(save(), save())) == ["ok", "revision_conflict"]
    async with actor_rls_session(_AUTHOR) as db:
        card = next(item for item in await lessons.list_lessons(db, _AUTHOR) if item["id"] == lesson_id)
        assert card["slice_count"] == 4 and card["discussion_count"] == 4
        assert card["sequence_duration_ms"] == 1300 and card["owner_name"] == "User 1" and not card["can_manage"]
        notes = await comments.list_comments(db, _AUTHOR, lesson_id)
        assert {note["start_ms"]: note["slice_id"] for note in notes} == {
            100: str(sid),
            400: str(sid),
            500: str(middle.id),
            800: str(right.id),
        }
        assert all(not note["can_delete"] for note in notes)
        with pytest.raises(ClipLessonError, match="editing_not_finished"):
            await comments.add_comment(
                db, _AUTHOR, lesson_id, CommentBody(body="out", slice_id=sid, source_version=1, start_ms=100)
            )
        _, ordered = await analysis.start_analysis(db, _AUTHOR, lesson_id, 1, 3)
        assert ordered and ordered.ranges == ((800, 1000), (500, 800), (0, 800))
        with pytest.raises(ClipLessonError, match="anchor_invalid"):
            await comments.add_comment(
                db, _AUTHOR, lesson_id, CommentBody(body="out", slice_id=sid, source_version=1, start_ms=500)
            )
    async with actor_rls_session(_ADMIN) as db:
        with pytest.raises(ClipLessonError, match="sequence_required"):
            await lessons.set_trim(db, _ADMIN, lesson_id, 0, 1000)
        with pytest.raises(ClipLessonError, match="slice_invalid"):
            duplicate = SequenceBody(title="bad", revision=3, slices=[left, left])
            await lessons.save_sequence(db, _ADMIN, lesson_id, duplicate)
        draft.slices = [copy, left]
        draft.revision = 3
        await lessons.save_sequence(db, _ADMIN, lesson_id, draft)
        notes = await comments.list_comments(db, _ADMIN, lesson_id)
        assert len(notes) == 4 and all(note["can_delete"] for note in notes)
        assert notes[0]["slice_id"] == str(right.id) and notes[0]["replies"]
        remaining = await comments.delete_comment(db, _ADMIN, lesson_id, int(str(notes[0]["id"])))
        assert len(remaining) == 3
    with patch.object(analysis, "staged_audio") as stage:
        await analysis.run_analysis(ordered)
        stage.assert_not_called()
    async with actor_rls_session(_AUTHOR) as db:
        assert (await analysis.read_analysis(db, _AUTHOR, lesson_id))["status"] == "idle"
        _, edited = await analysis.start_analysis(db, _AUTHOR, lesson_id, 1, 4)
        assert edited and edited.recording != ordered.recording


async def _replace_local(lesson_id: str) -> None:
    async with actor_rls_session(_ADMIN) as db:
        for revision, message in ((None, "revision_required"), (3, "revision_conflict")):
            with pytest.raises(ClipLessonError, match=message):
                await lessons.store_local_video(db, _ADMIN, lesson_id, "clip.mp4", b"bad", revision)
        previous = await lessons.get_visible_lesson(db, _ADMIN, lesson_id)
        path, _ = lessons.local_video_response_path(previous)
        assert path.read_bytes() == b"old"
        detail = await lessons.store_local_video(db, _ADMIN, lesson_id, "clip.mp4", b"new", 4)
        assert not detail["editing_finished"]
        assert not path.exists() and detail["revision"] == 5 and detail["source_version"] == 2
        assert len(await lessons.load_slices(db, lesson_id)) == 1
        with pytest.raises(ClipLessonError, match="source_changed"):
            await lessons.play_lesson(db, _ADMIN, lesson_id, 1)
        notes = await comments.list_comments(db, _ADMIN, lesson_id)
        assert len(notes) == 3 and all(note["source_version"] == 1 for note in notes)


async def _vod_race(lesson_id: str) -> None:
    async def refresh(_catalog: AsyncSession, media: VodMedia) -> VodMedia:
        media.duration_ms = 4500
        if media.file_id == "loser":
            async with actor_rls_session(_ADMIN) as other:
                await lessons.rename_lesson(other, _ADMIN, lesson_id, "Concurrent save")
        return media

    async def retry() -> str:
        async with actor_rls_session(_ADMIN) as db:
            try:
                detail = await lessons.attach_video(db, _ADMIN, lesson_id, "winner", "ctx", 6)
            except ClipLessonError as exc:
                assert exc.http_status == 409
                return exc.code
            assert detail["source_version"] == 3 and detail["duration_ms"] == 4500
            assert detail["revision"] == 7
            return "ok"

    with patch.object(catalog, "refresh_media_metadata", refresh):
        with pytest.raises(ClipLessonError, match="revision_conflict"):
            async with actor_rls_session(_ADMIN) as db:
                await lessons.attach_video(db, _ADMIN, lesson_id, "loser", "ctx", 5)
        async with system_rls_session() as db:
            assert not await db.scalar(select(VodMedia.id))
        assert sorted(await asyncio.gather(retry(), retry())) == ["ok", "revision_conflict"]
        async with actor_rls_session(_REVIEWER) as db:
            card = next(item for item in await lessons.list_lessons(db, _REVIEWER) if item["id"] == lesson_id)
            assert card["sequence_duration_ms"] == 4500
            assert not await db.scalar(select(VodMedia.id))
            sid = UUID((await lessons.load_slices(db, lesson_id))[0].id)
            _, vod_job = await analysis.start_analysis(db, _REVIEWER, lesson_id, 3, 7)
            assert vod_job and vod_job.file_id and not vod_job.video_key and not vod_job.task_id
            timed = CommentBody(body="out", slice_id=sid, source_version=3, start_ms=4000, end_ms=4501)
            with pytest.raises(ClipLessonError, match="anchor_invalid"):
                await comments.add_comment(db, _REVIEWER, lesson_id, timed)


async def _exercise() -> None:
    assert os.environ.get("CLIP_TEST_CLUSTER") == "isolated" and os.environ.get("PGPORT")
    engine = create_async_engine("postgresql+psycopg://", connect_args={"options": "-c lock_timeout=5s"})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(_schema)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        event.listen(Session, "after_begin", _actor_context)
        with (
            TemporaryDirectory() as directory,
            patch.object(storage, "_ROOT", Path(directory) / "clip-lessons"),
            patch.object(storage, "cos_credentials_configured", lambda: False),
            patch.object(rls_context, "open_async_session", sessions),
            patch.dict(os.environ, ENVIRONMENT="development"),
        ):
            await _check_visibility()
            lesson_id, sid = await _upload()
            job = await _analysis_race(lesson_id)
            await _post_observations(lesson_id, sid)
            await _split_and_reorder(lesson_id, sid)
            await _replace_local(lesson_id)
            with patch.object(analysis.providers, "collect_audio") as poll:
                await analysis.run_analysis(job)
                poll.assert_not_called()
            async with actor_rls_session(_AUTHOR) as db:
                assert (await analysis.read_analysis(db, _AUTHOR, lesson_id))["status"] == "idle"
            await _vod_race(lesson_id)
            async with actor_rls_session(_AUTHOR) as db:
                result, duplicate = await analysis.start_analysis(db, _AUTHOR, lesson_id, 3, 7)
                assert duplicate is None and result["status"] == "processing"
            await _shared_analysis()
            await _analysis_during_edit()
    finally:
        await engine.dispose()


def test_clip_lesson_transactions() -> None:
    """Run real migrations and concurrent transactions without using the application database."""
    runner = shutil.which("pg_virtualenv")
    if not runner or os.geteuid() == 0:
        pytest.skip("Requires pg_virtualenv and a non-root Linux user")
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env.update(CLIP_TEST_CLUSTER="isolated", DATABASE_URL="postgresql+psycopg://")
    result = subprocess.run(
        [runner, "-t", sys.executable, "-m", "tests.test_clip_lesson_postgres"],
        env=env,
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-4000:] or result.stdout[-1500:]


if __name__ == "__main__":
    asyncio.run(_exercise())
