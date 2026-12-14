"""Tests for Document Summary lite ingest service."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from zipfile import BadZipFile

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import SQLAlchemyError

from models.domain.knowledge_space import KnowledgeDocument
from services.knowledge.doc_summary_ingest import DocSummaryIngestService, _run_file_extract_job
from services.knowledge.doc_summary_recovery import EXTRACT_INTERRUPTED, extract_heartbeat
from services.redis.redis_async_ops import AsyncRedisOps


def _package() -> SimpleNamespace:
    """Build a minimal doc_summary package stub for ingest tests."""
    return SimpleNamespace(id=9, user_id=1, source="doc_summary", name="Test")


@pytest.fixture(autouse=True)
def mock_ingest_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the ingest guard without acquiring a live Redis lock."""
    lock = AsyncMock()
    lock.acquire.return_value = True
    monkeypatch.setattr("services.knowledge.doc_summary_ingest.DistributedLock", MagicMock(return_value=lock))


@pytest.mark.asyncio
async def test_completed_extract_survives_refresh_and_cache_outage() -> None:
    """A durable pointer must never go through the pre-commit cleanup path."""
    db = AsyncMock()
    db.refresh.side_effect = SQLAlchemyError("read connection unavailable")
    document = KnowledgeDocument(id=8, file_name="a.md", status="processing")
    service = DocSummaryIngestService(db, user_id=1)
    with (
        patch.object(service, "_stage_replacement", return_value=(document, [])),
        patch("services.knowledge.doc_summary_ingest.store_extracted_markdown", return_value={"object_id": "abc"}),
        patch("services.knowledge.doc_summary_ingest.delete_extracted_content") as remove,
        patch("services.knowledge.doc_summary_ingest.cache_extracted_text", side_effect=RedisConnectionError("down")),
    ):
        result = await service.persist_extracted(
            package_id=9,
            markdown="hello",
            source_filename="a.md",
            source_mime="text/markdown",
            file_size=5,
            ingest_source="upload",
            existing_document=document,
        )
    db.commit.assert_awaited_once()
    db.refresh.assert_not_awaited()
    db.rollback.assert_not_awaited()
    remove.assert_not_awaited()
    assert result.status == "completed"
    assert result.doc_metadata and result.doc_metadata["object_id"] == "abc"


@pytest.mark.asyncio
async def test_lost_commit_acknowledgement_preserves_stored_extract() -> None:
    """If the row already points to the new object it belongs to the user."""
    db = AsyncMock()
    db.commit.side_effect = [SQLAlchemyError("connection lost"), None]
    saved = KnowledgeDocument(id=8, file_name="a.md", status="completed", doc_metadata={"object_id": "abc"})
    db.scalar.return_value = saved
    service = DocSummaryIngestService(db, user_id=1)
    reservation = KnowledgeDocument(id=8, file_name="a.md")
    with (
        patch.object(service, "_stage_replacement", return_value=(reservation, [])),
        patch("services.knowledge.doc_summary_ingest.store_extracted_markdown", return_value={"object_id": "abc"}),
        patch("services.knowledge.doc_summary_ingest.delete_extracted_content") as remove,
        patch("services.knowledge.doc_summary_ingest.cache_extracted_text"),
    ):
        result = await service.persist_extracted(
            package_id=9,
            markdown="hello",
            source_filename="a.md",
            source_mime="text/markdown",
            file_size=5,
            ingest_source="upload",
            existing_document=reservation,
        )
    assert result is saved
    db.rollback.assert_awaited_once()
    remove.assert_not_awaited()


@pytest.mark.asyncio
async def test_ingest_text_persists_completed_document() -> None:
    """Pasted text delegates to persist_extracted and returns the completed document."""
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.delete = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=_package())))),
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))),
            MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=SimpleNamespace(id=1))))),
        ]
    )

    service = DocSummaryIngestService(db, user_id=1)
    with patch.object(service, "persist_extracted", new_callable=AsyncMock) as persist:
        doc = SimpleNamespace(id=55, status="completed")
        persist.return_value = doc
        result = await service.ingest_text(9, "Hello world", title="Note")
    assert result is doc
    persist.assert_awaited_once()


@pytest.mark.asyncio
async def test_ingest_text_voice_notes_replaces_only_matching_source() -> None:
    """Voice-note ingest keeps other Document Summary sources on the package."""
    db = AsyncMock()
    service = DocSummaryIngestService(db, user_id=1)
    with (
        patch.object(service, "get_package", new_callable=AsyncMock, return_value=_package()),
        patch.object(service, "_begin_exclusive_ingest", new_callable=AsyncMock) as begin_lock,
        patch.object(service, "persist_extracted", new_callable=AsyncMock) as persist,
    ):
        lock = AsyncMock()
        begin_lock.return_value = lock
        persist.return_value = SimpleNamespace(id=55, status="completed")
        await service.ingest_text(9, "hello from a meeting", title="Note", source_kind="voice_notes")

    persist.assert_awaited_once()
    assert persist.await_args is not None
    assert persist.await_args.kwargs["ingest_source"] == "voice_notes"
    lock.release.assert_awaited_once()


@pytest.mark.asyncio
async def test_ingest_file_schedules_background_job(tmp_path: Path) -> None:
    """File ingest copies into doc_summary_tmp and schedules async extract."""
    upload = tmp_path / "router-temp.bin"
    upload.write_bytes(b"hello-pdf")
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    pkg = _package()
    space = SimpleNamespace(id=3)
    db.scalar.return_value = space
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=pkg)))),
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))),
        ]
    )

    async def _insert_row(
        _db: object,
        _space_id: int,
        desired_name: str,
        build: Callable[[str], KnowledgeDocument],
    ) -> KnowledgeDocument:
        document = build(desired_name)
        document.id = 77
        return document

    service = DocSummaryIngestService(db, user_id=1)
    job_dir = tmp_path / "job"
    job_file = job_dir / "x.pdf"
    job_dir.mkdir()
    job_file.write_bytes(b"hello-pdf")

    def _close_scheduled(coro: object, **_kwargs: object) -> MagicMock:
        close = getattr(coro, "close", None)
        if callable(close):
            close()
        return MagicMock()

    with (
        patch("services.knowledge.doc_summary_ingest.write_upload_temp", return_value=(job_dir, job_file)),
        patch("services.knowledge.doc_summary_ingest.release_open_transaction", new_callable=AsyncMock),
        patch(
            "services.knowledge.doc_summary_ingest.asyncio.create_task",
            side_effect=_close_scheduled,
        ) as create_task,
        patch(
            "services.knowledge.doc_summary_ingest.insert_unique_named_row",
            new_callable=AsyncMock,
            side_effect=_insert_row,
        ),
    ):
        result = await service.ingest_file(9, str(upload), "x.pdf", "application/pdf", 9)

    assert result.status == "processing"
    assert result.processing_progress == "starting"
    assert create_task.called
    assert not upload.exists()


@pytest.mark.asyncio
async def test_ingest_file_rejects_non_doc_summary_package() -> None:
    """Upload ingest rejects packages that are not doc_summary source."""
    db = AsyncMock()
    pkg = SimpleNamespace(id=9, user_id=1, source="canvas", name="Other")
    db.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=pkg))))
    )
    service = DocSummaryIngestService(db, user_id=1)
    with pytest.raises(ValueError, match="not a Document Summary"):
        await service.ingest_file(9, "/tmp/x.pdf", "x.pdf", "application/pdf", 100)


@pytest.mark.asyncio
async def test_heartbeat_renews_only_while_job_is_live(tmp_path: Path) -> None:
    """Stop renewing once PostgreSQL no longer matches the active reservation."""
    db = AsyncMock()
    db.scalar.side_effect = [12, None]
    done = asyncio.Event()

    async def committed() -> None:
        if db.commit.await_count == 2:
            done.set()

    db.commit.side_effect = committed
    session = MagicMock()
    session.__aenter__.return_value = db
    with (
        patch("services.knowledge.doc_summary_recovery.user_rls_session", return_value=session),
        patch("services.knowledge.doc_summary_recovery._HEARTBEAT_SECONDS", 0),
        patch("services.knowledge.doc_summary_recovery.os.utime") as touch,
    ):
        async with extract_heartbeat(1, 12, str(tmp_path)):
            await asyncio.wait_for(done.wait(), timeout=3)
    touch.assert_called_once_with(str(tmp_path), None)
    assert db.scalar.await_count == 2


@pytest.mark.asyncio
async def test_text_reservation_renews_while_storage_is_slow() -> None:
    """Pastes/web imports have a processing row but no upload directory to touch."""
    reservation = KnowledgeDocument(id=12, batch_id=9, status="processing", file_name="note.md")
    db = AsyncMock()
    service = DocSummaryIngestService(db, user_id=1)
    renewal = asyncio.Event()
    heartbeat_db = AsyncMock()
    heartbeat_db.scalar.side_effect = [SQLAlchemyError("temporary"), 12, None]
    heartbeat_db.commit.side_effect = renewal.set
    session = MagicMock()
    session.__aenter__.return_value = heartbeat_db

    async def store(_text: str, *, object_id: str) -> dict[str, str]:
        await asyncio.wait_for(renewal.wait(), timeout=3)
        return {"object_id": object_id}

    with (
        patch("services.knowledge.doc_summary_ingest.ensure_space", return_value=SimpleNamespace(id=3)),
        patch.object(service, "_stage_replacement", return_value=(reservation, [])),
        patch("services.knowledge.doc_summary_ingest.insert_unique_named_row", return_value=reservation),
        patch("services.knowledge.doc_summary_ingest.store_extracted_markdown", side_effect=store),
        patch("services.knowledge.doc_summary_ingest.cache_extracted_text"),
        patch("services.knowledge.doc_summary_recovery.user_rls_session", return_value=session),
        patch("services.knowledge.doc_summary_recovery._HEARTBEAT_SECONDS", 0),
        patch("services.knowledge.doc_summary_recovery.os.utime") as touch,
    ):
        result = await service.persist_extracted(
            package_id=9,
            markdown="hello",
            source_filename="note.md",
            source_mime="text/markdown",
            file_size=5,
            ingest_source="paste",
        )
    assert result.status == "completed"
    assert heartbeat_db.scalar.await_count >= 2
    touch.assert_not_called()


@pytest.mark.asyncio
async def test_cancelled_paste_discards_unpublished_reservation() -> None:
    """A cancelled request cannot block new uploads until the scheduled recovery pass."""
    db = AsyncMock()
    reservation = KnowledgeDocument(id=12, batch_id=9, status="processing", file_name="note.md")
    service = DocSummaryIngestService(db, user_id=1)
    with (
        patch("services.knowledge.doc_summary_ingest.ensure_space", return_value=SimpleNamespace(id=3)),
        patch("services.knowledge.doc_summary_ingest.insert_unique_named_row", return_value=reservation),
        patch("services.knowledge.doc_summary_ingest.store_extracted_markdown", side_effect=asyncio.CancelledError),
        patch("services.knowledge.doc_summary_ingest.lock_sources") as lock_sources,
        pytest.raises(asyncio.CancelledError),
    ):
        await service.persist_extracted(
            package_id=9,
            markdown="hello",
            source_filename="note.md",
            source_mime="text/markdown",
            file_size=5,
            ingest_source="paste",
        )
    lock_sources.assert_not_awaited()
    db.rollback.assert_awaited_once()
    db.execute.assert_awaited_once()
    deletion = db.execute.await_args.args[0]
    assert deletion.is_delete
    assert set(deletion.compile().params.values()) == {12, 9, "processing"}
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("replacement_status", ["processing", "failed"])
async def test_replacement_keeps_last_completed_extract_available(replacement_status: str) -> None:
    """The latest attempt and the readable extract can be different document rows."""
    service = DocSummaryIngestService(AsyncMock(), user_id=1)
    sources = [
        KnowledgeDocument(id=12, status=replacement_status, file_name="new.md"),
        KnowledgeDocument(id=11, status="completed", file_name="old.md", doc_metadata={"object_id": "old"}),
    ]
    with (
        patch.object(service, "get_package", return_value=_package()),
        patch.object(service, "list_package_documents", return_value=sources),
        patch("services.knowledge.doc_summary_ingest.release_open_transaction"),
        patch("services.knowledge.doc_summary_ingest.fetch_extracted_markdown_cached", return_value="saved") as fetch,
    ):
        result = await service.fetch_package_extract(9)
    metadata = {"object_id": "old", "source_filename": "old.md"}
    assert result == ("saved", metadata)
    fetch.assert_awaited_once_with(9, metadata)


@pytest.mark.asyncio
@pytest.mark.parametrize("new_status", ["failed", "completed", None])
async def test_late_worker_cannot_revive_abandoned_extract(tmp_path: Path, new_status: str | None) -> None:
    """A stalled worker returning from OCR must respect recovery, replacement and deletion."""
    active = SimpleNamespace(id=12, batch_id=9, status="processing")
    retired = SimpleNamespace(id=12, batch_id=9, status=new_status) if new_status else None
    db = AsyncMock()
    db.get.side_effect = [active, retired, retired]
    session = MagicMock()
    session.__aenter__.return_value = db
    with (
        patch("services.knowledge.doc_summary_ingest.user_rls_session", return_value=session),
        patch("services.knowledge.doc_summary_ingest.DocumentProcessor.extract_text", return_value="late"),
        patch.object(AsyncRedisOps, "set_with_ttl") as cache_write,
        patch("services.knowledge.doc_summary_ingest.release_open_transaction"),
        patch.object(DocSummaryIngestService, "persist_extracted") as persist,
    ):
        await _run_file_extract_job(
            user_id=1,
            package_id=9,
            document_id=12,
            source_path=str(tmp_path / "note.txt"),
            job_dir=str(tmp_path / "job"),
            file_type="text/plain",
            source_filename="note.txt",
            file_size=4,
        )
    persist.assert_not_awaited()
    cache_write.assert_not_awaited()
    db.commit.assert_awaited_once()
    if retired:
        assert retired.status == new_status


@pytest.mark.asyncio
async def test_run_file_extract_job_cleans_temp_on_success(tmp_path: Path) -> None:
    """Background job stores markdown and removes the temp job directory."""
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    source = job_dir / "note.txt"
    source.write_text("hello extracted", encoding="utf-8")

    document = SimpleNamespace(
        id=12,
        batch_id=9,
        status="processing",
        processing_progress="starting",
        processing_progress_percent=5,
        error_message=None,
        doc_metadata={"temp_job_dir": str(job_dir)},
        file_path="",
        file_name="note.txt",
    )

    db = AsyncMock()
    db.commit = AsyncMock()
    db.get = AsyncMock(return_value=document)
    db.refresh = AsyncMock()

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=db)
    session_cm.__aexit__ = AsyncMock(return_value=None)

    with (
        patch("services.knowledge.doc_summary_ingest.user_rls_session", return_value=session_cm),
        patch.object(DocSummaryIngestService, "persist_extracted", new_callable=AsyncMock) as persist,
        patch("services.knowledge.doc_summary_ingest.release_open_transaction", new_callable=AsyncMock),
        patch("services.knowledge.doc_summary_ingest.remove_job_dir") as remove_job,
    ):
        persist.return_value = document
        await _run_file_extract_job(
            user_id=1,
            package_id=9,
            document_id=12,
            source_path=str(source),
            job_dir=str(job_dir),
            file_type="text/plain",
            source_filename="note.txt",
            file_size=15,
        )

    persist.assert_awaited_once()
    remove_job.assert_called_once_with(str(job_dir))


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [ValueError("boom"), BadZipFile("corrupt archive")])
async def test_run_file_extract_job_cleans_temp_on_failure(tmp_path: Path, error: Exception) -> None:
    """Failed extract still deletes temporary originals."""
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    source = job_dir / "bad.pdf"
    source.write_bytes(b"%PDF-1.4")

    document = SimpleNamespace(
        id=12,
        batch_id=9,
        status="processing",
        processing_progress="starting",
        processing_progress_percent=5,
        error_message=None,
        doc_metadata={"temp_job_dir": str(job_dir)},
        file_path="",
        file_name="bad.pdf",
    )

    db = AsyncMock()
    db.commit = AsyncMock()
    db.get = AsyncMock(return_value=document)

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=db)
    session_cm.__aexit__ = AsyncMock(return_value=None)

    with (
        patch("services.knowledge.doc_summary_ingest.user_rls_session", return_value=session_cm),
        patch(
            "services.knowledge.doc_summary_ingest.DocumentProcessor.extract_text",
            side_effect=error,
        ),
        patch("services.knowledge.doc_summary_ingest.release_open_transaction", new_callable=AsyncMock),
        patch("services.knowledge.doc_summary_ingest.remove_job_dir") as remove_job,
    ):
        await _run_file_extract_job(
            user_id=1,
            package_id=9,
            document_id=12,
            source_path=str(source),
            job_dir=str(job_dir),
            file_type="application/pdf",
            source_filename="bad.pdf",
            file_size=8,
        )

    assert document.status == "failed"
    assert document.error_message == str(error)
    assert document.processing_progress_percent == 0
    assert not document.doc_metadata.get("temp_job_dir")
    remove_job.assert_called_once_with(str(job_dir))


@pytest.mark.asyncio
async def test_cancelled_file_job_releases_its_reservation(tmp_path: Path) -> None:
    """Propagate cancellation after publishing failure so retries need not wait for the sweeper."""
    job = tmp_path / "job"
    job.mkdir()
    document = KnowledgeDocument(
        id=12,
        batch_id=9,
        status="processing",
        doc_metadata={"temp_job_dir": str(job), "temp_source_path": str(job / "note.txt")},
    )
    db = AsyncMock()
    db.get.return_value = document
    session = MagicMock()
    session.__aenter__.return_value = db
    with (
        patch("services.knowledge.doc_summary_ingest.user_rls_session", return_value=session),
        patch("services.knowledge.doc_summary_ingest.release_open_transaction", side_effect=asyncio.CancelledError),
        pytest.raises(asyncio.CancelledError),
    ):
        await _run_file_extract_job(
            user_id=1,
            package_id=9,
            document_id=12,
            source_path=str(job / "note.txt"),
            job_dir=str(job),
            file_type="text/plain",
            source_filename="note.txt",
            file_size=4,
        )
    assert document.status == document.processing_progress == "failed"
    assert document.error_message == EXTRACT_INTERRUPTED
    assert document.doc_metadata == {}
    assert db.commit.await_count == 2
    assert not job.exists()


@pytest.mark.asyncio
async def test_persist_extracted_uses_unique_space_filename() -> None:
    """A second paste in the same knowledge space must not reuse file_name."""
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    sources: list[KnowledgeDocument] = []

    async def _insert_row(
        _db: object,
        _space_id: int,
        _desired: str,
        build: Callable[[str], KnowledgeDocument],
    ) -> KnowledgeDocument:
        document = build("Pasted note_1.md")
        document.id = 88
        sources.append(document)
        return document

    service = DocSummaryIngestService(db, user_id=5)
    space = SimpleNamespace(id=19)

    with (
        patch("services.knowledge.doc_summary_ingest.ensure_space", return_value=space),
        patch("services.knowledge.doc_summary_ingest.lock_package", return_value=_package()),
        patch("services.knowledge.doc_summary_ingest.lock_sources", return_value=sources),
        patch(
            "services.knowledge.doc_summary_ingest.insert_unique_named_row",
            new_callable=AsyncMock,
            side_effect=_insert_row,
        ) as insert_row,
        patch(
            "services.knowledge.doc_summary_ingest.store_extracted_markdown",
            new_callable=AsyncMock,
            return_value={"storage": "local", "object_id": "obj1"},
        ),
        patch(
            "services.knowledge.doc_summary_ingest.build_storage_metadata",
            return_value={"extract_char_count": 5, "storage": "local"},
        ) as build_meta,
        patch("services.knowledge.doc_summary_ingest.cache_extracted_text", new_callable=AsyncMock) as cache,
        patch("services.knowledge.doc_summary_ingest.new_object_id", return_value="obj1"),
    ):
        result = await service.persist_extracted(
            package_id=47,
            markdown="hello",
            source_filename="Pasted note.md",
            source_mime="text/markdown",
            file_size=5,
            ingest_source="paste",
            extra_metadata={"object_id": "wrong", "storage": "cos"},
        )

    insert_row.assert_awaited_once()
    called = insert_row.await_args
    assert called is not None
    assert called.args[1:3] == (19, "Pasted note.md")
    assert result.file_name == "Pasted note_1.md"
    assert result.doc_metadata and result.doc_metadata["storage"] == "local"
    cache.assert_awaited_once_with(47, "obj1", "hello")
    assert build_meta.call_args.kwargs["source_filename"] == "Pasted note_1.md"
