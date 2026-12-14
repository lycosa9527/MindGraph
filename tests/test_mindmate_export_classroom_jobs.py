"""Offline regression tests for export and classroom dispatch/checkpoint races."""

from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from models.domain.mind_classroom import MindClassroomJob
from models.domain.mindmate_export_job import MindmateExportJob
from routers.api import mindmate_export_jobs as routes
from services.dify.export import job_runner, job_storage
from services.dify.export.collect_service import CollectResult
from services.dify.export.raw_collect_backend import ExportSourceRouter
from services.dify.export.target_resolution import ExportTargetResult
from services.dify.export.transcript import ExportConversation, ExportConversationSummary
from services.mind_classroom import job_manifest

pytestmark = pytest.mark.asyncio


@pytest.fixture(name="store")
def _store() -> Iterator[Session]:
    """Exercise SQLAlchemy's actual non-expiring identity map and JSON change tracking."""
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        for model in (MindClassroomJob, MindmateExportJob):
            table = model.metadata.tables[model.__tablename__]
            connection.exec_driver_sql(str(CreateTable(table).compile(dialect=postgresql.dialect())))
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture(name="db")
def _db(store: Session, monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Drive async service calls against local SQL; isolate all notifications."""
    db = AsyncMock(spec=AsyncSession)
    for method in ("execute", "scalar", "get", "commit", "flush", "refresh"):
        getattr(db, method).side_effect = getattr(store, method)
    monkeypatch.setattr(job_runner, "rls_async_session", Mock(return_value=nullcontext(db)))
    monkeypatch.setattr(job_manifest, "system_rls_session", Mock(return_value=nullcontext(db)))
    monkeypatch.setattr(job_manifest, "publish_classroom_job_snapshot", AsyncMock())
    monkeypatch.setattr(job_runner, "publish_export_job_progress", AsyncMock())
    monkeypatch.setattr(routes, "publish_export_job_progress", AsyncMock())
    monkeypatch.setattr(routes, "publish_export_job_control", AsyncMock())
    monkeypatch.setattr(routes, "get_client_ip", Mock(return_value="127.0.0.1"))
    monkeypatch.setattr(routes, "security_log", Mock())
    monkeypatch.setattr(job_runner, "security_log", Mock())
    return db


@pytest.fixture(name="job")
def _job(store: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> MindmateExportJob:
    """One pending export, without a broker, dump import or network access."""
    monkeypatch.setattr(job_storage, "TEMP_EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(job_runner, "current_task", SimpleNamespace(request=SimpleNamespace(id="first")))
    monkeypatch.setattr(ExportSourceRouter, "bootstrap", Mock(return_value=ExportSourceRouter()))
    monkeypatch.setattr(ExportSourceRouter, "from_store", Mock(return_value=ExportSourceRouter()))
    monkeypatch.setattr(job_runner, "count_export_users", AsyncMock(return_value=0))
    row = MindmateExportJob(id=1, created_by_user_id=2, status="pending", celery_task_id="first")
    store.add(row)
    store.commit()
    return row


def _external_change(store: Session, **values: object) -> None:
    """Change committed state without updating the worker's cached instance."""
    store.execute(update(MindmateExportJob).values(**values).execution_options(synchronize_session=False))
    store.commit()


def _assert_lock(statement) -> None:
    assert "FOR UPDATE" in str(statement.compile(dialect=postgresql.dialect()))


@pytest.mark.parametrize("status", ["running", "paused", "cancelled", "completed", "failed"])
async def test_delivery_claim_requires_fresh_pending_row(
    db: AsyncMock, store: Session, job: MindmateExportJob, status: str
) -> None:
    """A delayed or duplicate delivery cannot restart an existing run."""
    _external_change(store, status=status)
    assert job.status == "pending"
    await job_runner.run_export_job(job.id, 2)
    _assert_lock(db.execute.call_args.args[0])
    assert job.status == status
    db.commit.assert_not_awaited()


async def test_resume_reserves_one_new_delivery(
    db: AsyncMock, store: Session, job: MindmateExportJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first resume commits pending before publish, rejecting duplicates and old deliveries."""
    _external_change(store, status="paused")
    task = Mock()
    monkeypatch.setattr(routes, "run_mindmate_export_job", task)
    user = MagicMock(id=2)
    result = await routes.resume_export_job(MagicMock(), job.id, user, db, "en")
    assert result["job"]["status"] == "pending"
    _assert_lock(db.execute.call_args.args[0])
    assert job.celery_task_id and job.celery_task_id != "first"
    task.apply_async.assert_called_once_with(args=(1, 2), task_id=job.celery_task_id)
    with pytest.raises(HTTPException) as caught:
        await routes.resume_export_job(MagicMock(), job.id, user, db, "en")
    assert caught.value.status_code == 400
    task.apply_async.assert_called_once()
    await job_runner.run_export_job(job.id, 2)
    assert job.status == "pending"


@pytest.mark.parametrize("worker_claimed", [True, False])
async def test_resume_broker_error_only_reverts_own_pending_dispatch(
    db: AsyncMock, store: Session, job: MindmateExportJob, monkeypatch: pytest.MonkeyPatch, worker_claimed: bool
) -> None:
    """A late broker exception must not reset a run that already started."""
    _external_change(store, status="paused")

    def _send(**_kwargs: object) -> None:
        if worker_claimed:
            _external_change(store, status="running")
        raise ConnectionError("broker")

    task = Mock()
    task.apply_async.side_effect = _send
    monkeypatch.setattr(routes, "run_mindmate_export_job", task)
    if worker_claimed:
        await routes.resume_export_job(MagicMock(), job.id, MagicMock(id=2), db, "en")
        assert job.status == "running"
    else:
        with pytest.raises(HTTPException) as caught:
            await routes.resume_export_job(MagicMock(), job.id, MagicMock(id=2), db, "en")
        assert caught.value.status_code == 503
        assert job.status == "paused"


def _summary(number: int) -> ExportConversationSummary:
    return ExportConversationSummary(str(number), "chat", 1, 1, "user", 2, "owner", "web", 1, 100 - number)


async def test_interrupted_target_page_does_not_advance(
    db: AsyncMock, store: Session, job: MindmateExportJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pause observed within a target page discards its incomplete collection."""
    monkeypatch.setattr(job_runner, "count_export_users", AsyncMock(return_value=2))
    page = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    monkeypatch.setattr(job_runner, "load_export_users_page", AsyncMock(return_value=page))
    monkeypatch.setattr(job_runner, "build_export_targets", AsyncMock(return_value=ExportTargetResult()))

    async def _interrupt(*_args, options, **_kwargs):
        assert await options.control()
        _external_change(store, status="paused")
        assert not await options.control()
        return CollectResult(summaries=[_summary(1)], warnings=["partial"])

    monkeypatch.setattr(job_runner, "collect_conversation_summaries_batch", _interrupt)
    await job_runner.run_export_job(job.id, 2)
    _assert_lock(db.scalar.call_args.args[0])
    store.refresh(job)
    assert job.status == "paused" and job.checkpoint is None
    assert not await job_storage.load_summaries_jsonl(job.id)
    assert not await job_storage.load_warnings_jsonl(job.id)


async def test_mid_chunk_resume_replays_only_the_uncommitted_chunk(
    db: AsyncMock, store: Session, job: MindmateExportJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Persist multiple JSON cursor updates and discard partial results from the old task."""
    monkeypatch.setattr(job_runner, "MESSAGE_BATCH", 2)
    await job_storage.append_summaries_jsonl(job.id, [_summary(i) for i in range(6)])
    seen = []

    async def _collect(_db, chunk, *, options, **_kwargs):
        seen.append(chunk[0].conversation_id)
        if len(seen) == 3:
            _external_change(store, status="running", celery_task_id="second")
            assert not await options.control()
            chunk = chunk[:1]
        return [ExportConversation(**item.to_dict()) for item in chunk], [], {}

    monkeypatch.setattr(job_runner, "collect_messages_for_summaries", _collect)
    await job_runner.run_export_job(job.id, 2)
    _assert_lock(db.scalar.call_args.args[0])
    store.refresh(job)
    assert job.checkpoint and job.checkpoint["messages_summary_offset"] == 4
    assert await job_storage.count_jsonl_lines(job.id) == 4
    _external_change(store, status="pending")
    monkeypatch.setattr(job_runner, "current_task", SimpleNamespace(request=SimpleNamespace(id="second")))
    await job_runner.run_export_job(job.id, 2)
    store.refresh(job)
    assert job.status == "completed"
    assert seen == ["0", "2", "4", "4"]
    assert [c.conversation_id for c in await job_storage.load_conversations_jsonl(job.id)] == list("012345")


@pytest.mark.parametrize("fail", [True, False])
async def test_cancel_during_artifact_write_wins_over_completion_or_failure(
    db: AsyncMock, store: Session, job: MindmateExportJob, monkeypatch: pytest.MonkeyPatch, fail: bool
) -> None:
    """Neither the success nor exception path may publish a cancelled artifact."""

    async def _write(_bundle, _fmt, path: Path) -> bytes:
        path.write_bytes(b"partial")
        _external_change(store, status="cancelled")
        if fail:
            raise OSError("disk")
        return b"partial"

    monkeypatch.setattr(job_runner, "write_artifact", _write)
    await job_runner.run_export_job(job.id, 2)
    _assert_lock(db.execute.call_args.args[0])
    store.refresh(job)
    assert job.status == "cancelled" and job.artifact_path is None
    assert not list(job_storage.export_job_dir(job.id).iterdir())


@pytest.mark.parametrize("status", ["queued", "planning", "generating", "ready", "partial", "failed", "cancelled"])
async def test_classroom_late_dispatch_preserves_worker_state(db: AsyncMock, store: Session, status: str) -> None:
    """An acknowledgement or watchdog failure must recheck status after acquiring the lock."""
    row = MindClassroomJob(id="job", user_id=2, spec_snapshot={}, settings={}, spec_hash="test", status="queued")
    store.add(row)
    store.commit()
    store.execute(
        update(MindClassroomJob)
        .values(status=status, current_stage="stage", progress={"n": 3}, celery_task_id="worker")
        .execution_options(synchronize_session=False)
    )
    store.commit()
    assert await job_manifest.mark_job_queued(row.id, celery_task_id="dispatch") == status
    _assert_lock(db.execute.call_args.args[0])
    if status == "queued":
        db.commit.assert_awaited_once()
        assert row.celery_task_id == "dispatch" and row.attempts
    else:
        assert await job_manifest.mark_job_failed(row.id, "timeout", expected_status="queued") == status
        db.commit.assert_not_awaited()
        assert row.celery_task_id == "worker" and not row.attempts
    assert row.status == status and row.current_stage == "stage" and row.progress == {"n": 3}
