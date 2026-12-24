"""Offline coverage of document claims, publication and replacement boundaries."""

from pathlib import Path
from unittest.mock import ANY, AsyncMock, MagicMock, call, patch

import pytest
from celery.exceptions import Retry
from kombu.exceptions import OperationalError
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import DocumentBatch, DocumentVersion, KnowledgeDocument
from services.knowledge import document_cleanup
from services.knowledge.document_dispatch import dispatch_documents
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.knowledge_space_service import KnowledgeSpaceService
from services.knowledge.personal_knowledge_publish import publish_personal_knowledge
from tasks.knowledge_space_tasks import _process_document_async, process_document_task


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [True, False])
@pytest.mark.parametrize("summary", [True, False])
async def test_document_cleanup_only_after_commit(tmp_path: Path, fail: bool, summary: bool) -> None:
    """Rollback retains all versions; cleanup outages cannot undo a durable deletion."""
    source, previous = tmp_path / "current", tmp_path / "previous"
    source.write_bytes(b"current")
    previous.write_bytes(b"previous")
    db = AsyncMock(spec=AsyncSession)
    db.scalar.return_value = KnowledgeDocument(
        id=9,
        batch_id=5,
        file_path=str(source),
        versions=[DocumentVersion(file_path=str(previous))],
        doc_metadata={"doc_summary_lite": True, "object_id": "abc"} if summary else {"vibeflow": True},
    )
    with (
        patch.object(document_cleanup, "delete_extracted_content", side_effect=OSError("COS down")) as cos,
        patch.object(document_cleanup, "delete_document_objects") as oss,
        patch.object(document_cleanup, "clear_package_redis") as evict,
    ):

        def commit() -> None:
            assert source.exists() and previous.exists()
            cos.assert_not_awaited()
            oss.assert_not_called()
            evict.assert_not_awaited()
            if fail:
                raise SQLAlchemyError("commit failed")

        db.commit.side_effect = commit
        service = KnowledgeSpaceService(db, 7)
        if fail:
            with pytest.raises(SQLAlchemyError):
                await service.delete_document(9)
            db.rollback.assert_awaited_once()
            cos.assert_not_awaited()
            oss.assert_not_called()
            evict.assert_not_awaited()
        else:
            await service.delete_document(9)
            db.rollback.assert_not_awaited()
            if summary:
                cos.assert_awaited_once()
                evict.assert_awaited_once_with(5, "abc", clear_status=True)
            else:
                oss.assert_called_once_with(7, 5, 9)
    assert source.exists() is fail and previous.exists() is fail


def _create_claim_tables(conn: Connection) -> None:
    """Use only the columns involved in the production UPDATE statements."""
    conn.exec_driver_sql("CREATE TABLE knowledge_spaces (id INTEGER, user_id INTEGER)")
    conn.exec_driver_sql("INSERT INTO knowledge_spaces VALUES (1, 7), (2, 8)")
    conn.exec_driver_sql("CREATE TABLE document_batches (id INTEGER, user_id INTEGER, name TEXT, source TEXT)")
    conn.exec_driver_sql(
        "INSERT INTO document_batches VALUES (1, 7, 'Files', 'canvas'), (2, 7, 'Extract', 'doc_summary'), "
        "(3, 7, NULL, NULL), (4, 8, 'Other', 'canvas')"
    )
    conn.exec_driver_sql(
        "CREATE TABLE knowledge_documents (id INTEGER PRIMARY KEY, space_id INTEGER, status TEXT, "
        "processing_progress TEXT, processing_progress_percent INTEGER, updated_at DATETIME, "
        "file_path TEXT, error_message TEXT, batch_id INTEGER DEFAULT 1, processing_task_id TEXT)"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("reindex", [True, False])
async def test_claim_is_conditional_and_recovers_per_document(reindex: bool) -> None:
    """Execute real conditional UPDATEs locally; a rollback must not affect later IDs."""
    initial = "completed" if reindex else "pending"
    engine = create_engine("sqlite://")
    with engine.connect() as conn:
        _create_claim_tables(conn)
        conn.execute(
            text("INSERT INTO knowledge_documents (id, space_id, status, file_path) VALUES (:id, :space, :state, 'x')"),
            [{"id": i, "space": 2 if i == 4 else 1, "state": initial} for i in range(1, 6)],
        )
        conn.commit()
        db = AsyncMock(spec=AsyncSession)
        db.execute.side_effect = conn.execute
        db.rollback.side_effect = conn.rollback

        def commit() -> None:
            if db.commit.await_count == 1:
                raise SQLAlchemyError("first claim failed")
            conn.commit()

        db.commit.side_effect = commit
        submit = MagicMock(side_effect=[OperationalError("broker down"), None, None])
        accepted = await dispatch_documents(db, 7, [1, 2, 3, 3, 4, 5], submit, reindex=reindex)
        assert accepted == [3, 5]
        assert submit.call_args_list == [call(7, 2, ANY), call(7, 3, ANY), call(7, 5, ANY)]
        assert len({item.args[2] for item in submit.call_args_list}) == 3
        db.rollback.assert_awaited_once()
        rows = conn.exec_driver_sql("SELECT status, processing_progress FROM knowledge_documents ORDER BY id")
        assert rows.all() == [
            (initial, None),
            ("completed" if reindex else "failed", None),
            ("processing", "queued"),
            (initial, None),
            ("processing", "queued"),
        ]
    engine.dispose()


@pytest.mark.asyncio
async def test_generic_dispatch_excludes_nonpersonal_and_unowned_sources() -> None:
    """Generic start-processing cannot change a summary, anonymous, missing or foreign folder."""
    engine = create_engine("sqlite://")
    with engine.connect() as conn:
        _create_claim_tables(conn)
        conn.execute(
            text(
                "INSERT INTO knowledge_documents (id, space_id, batch_id, status, file_path) "
                "VALUES (:id, 1, :folder, 'failed', 'retained')"
            ),
            [{"id": i, "folder": folder} for i, folder in enumerate((None, 2, 3, 4, 99), start=1)],
        )
        db = AsyncMock(spec=AsyncSession)
        db.execute.side_effect = conn.execute
        db.commit.side_effect = conn.commit
        submit = MagicMock()
        assert not await dispatch_documents(db, 7, [1, 2, 3, 4, 5], submit)
        submit.assert_not_called()
        assert conn.exec_driver_sql("SELECT count(*) FROM knowledge_documents WHERE status='failed'").scalar() == 5
    engine.dispose()


@pytest.mark.asyncio
async def test_dispatch_timeout_cannot_revert_worker_progress() -> None:
    """Race an accepted task starting between queue commit and broker timeout."""
    engine = create_engine("sqlite://")
    with engine.connect() as conn:
        _create_claim_tables(conn)
        conn.exec_driver_sql(
            "INSERT INTO knowledge_documents (id, space_id, status, file_path) VALUES (1, 1, 'pending', 'x')"
        )
        db = AsyncMock(spec=AsyncSession)

        def execute(statement):
            if db.execute.await_count == 2:
                conn.exec_driver_sql("UPDATE knowledge_documents SET processing_progress='extracting'")
            return conn.execute(statement)

        db.execute.side_effect = execute
        db.commit.side_effect = conn.commit
        assert not await dispatch_documents(db, 7, [1], MagicMock(side_effect=TimeoutError()))
        assert conn.exec_driver_sql("SELECT processing_progress FROM knowledge_documents").scalar() == "extracting"
    engine.dispose()


@pytest.mark.asyncio
async def test_reindex_and_redelivery_skip_removed_originals(tmp_path: Path) -> None:
    """A published folder without source bytes must remain ready for retrieval."""
    db = AsyncMock(spec=AsyncSession)
    service = KnowledgePackageService(db, 7)
    package = DocumentBatch(id=1, source="knowledge_space")
    published = KnowledgeDocument(id=9, status="completed", file_path="", doc_metadata={"vibeflow": True})
    missing = KnowledgeDocument(id=10, status="completed", file_path=str(tmp_path / "removed"))
    submit = MagicMock()
    with (
        patch.object(service, "get_package", return_value=package),
        patch.object(service, "get_package_documents", return_value=[published, missing]),
    ):
        response = await service.reindex_package_sections(1, submit)
    assert response["enqueued_ids"] == []
    submit.assert_not_called()
    db.scalar.return_value = None
    assert not await service.ks.process_document(9, "old", "late")
    db.commit.assert_not_awaited()
    assert published.status == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_original_removal_follows_completion_commit(tmp_path: Path, fail: bool) -> None:
    """Keep the retry source if the final database write fails after OSS upload."""
    original = tmp_path / "note.md"
    original.write_text("hello", encoding="utf-8")
    document = KnowledgeDocument(
        id=1, batch_id=3, file_path=str(original), file_name="note.md", processing_task_id="run"
    )
    db = AsyncMock(spec=AsyncSession)
    db.scalar.side_effect = ["canvas", "canvas", document]

    def commit() -> None:
        assert original.is_file()
        if fail and document.status == "completed":
            raise SQLAlchemyError("commit failed")

    db.commit.side_effect = commit
    with (
        patch("services.knowledge.personal_knowledge_publish.build_vibeflow_pieces", return_value=[MagicMock()]),
        patch("services.knowledge.personal_knowledge_publish.upload_pieces", return_value=True),
    ):
        if fail:
            with pytest.raises(SQLAlchemyError):
                await publish_personal_knowledge(db, 7, document, "hello", [])
        else:
            assert await publish_personal_knowledge(db, 7, document, "hello", [])
    assert original.exists() is fail


@pytest.mark.asyncio
@pytest.mark.parametrize("retained", [False, True])
async def test_update_preserves_old_bytes_and_uses_client_extension(tmp_path: Path, retained: bool) -> None:
    """A same-name replacement cannot turn the incoming bytes into the old version."""
    original = tmp_path / "7" / "9_note.md"
    original.parent.mkdir()
    if retained:
        original.write_text("before", encoding="utf-8")
    incoming = tmp_path / "tmp123"
    incoming.write_text("after", encoding="utf-8")
    document = KnowledgeDocument(
        id=9, file_name="note.md", file_path=str(original) if retained else "", status="completed", version=1
    )
    db = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.scalars.return_value.first.return_value = document
    db.execute.return_value = result
    service = KnowledgeSpaceService(db, 7)
    service.storage_dir = tmp_path
    with patch.object(service, "process_document") as publish:
        updated = await service.update_document(9, str(incoming), "../note.md")
    publish.assert_awaited_once_with(9, updated.processing_task_id, ANY)
    assert updated.file_name == "note.md"
    assert updated.file_type == "text/markdown"
    assert updated.version == 2
    assert Path(updated.file_path).read_bytes() == b"after"
    if retained:
        version = db.add.call_args.args[0]
        assert isinstance(version, DocumentVersion)
        assert version.version_number == 1
        assert Path(version.file_path).read_bytes() == b"before"
    else:
        db.add.assert_not_called()


@pytest.mark.asyncio
async def test_rollback_flush_failure_keeps_both_sources(tmp_path: Path) -> None:
    """A failed revision write must never overwrite either side of the rollback."""
    current = tmp_path / "9_note.md"
    current.write_bytes(b"current")
    snapshot = tmp_path / "v1_note.md"
    snapshot.write_bytes(b"snapshot")
    version = DocumentVersion(document_id=9, version_number=1, file_path=str(snapshot))
    document = KnowledgeDocument(
        id=9, file_name="note.md", file_path=str(current), status="completed", version=2, versions=[version]
    )
    db = AsyncMock(spec=AsyncSession)
    doc_result, version_result = MagicMock(), MagicMock()
    doc_result.scalars.return_value.first.return_value = document
    version_result.scalars.return_value.first.return_value = version
    db.execute.side_effect = [doc_result, version_result]
    db.flush.side_effect = SQLAlchemyError("failed revision")
    service = KnowledgeSpaceService(db, 7)
    service.storage_dir = tmp_path
    with patch.object(service, "process_document") as publish, pytest.raises(SQLAlchemyError):
        await service.rollback_document(9, 1)
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
    publish.assert_not_awaited()
    assert current.read_bytes() == b"current"
    assert snapshot.read_bytes() == b"snapshot"
    assert not list((tmp_path / "7").iterdir())


@pytest.mark.asyncio
@pytest.mark.parametrize("owned", [True, False])
async def test_retry_only_follows_an_owned_failure(owned: bool) -> None:
    """An obsolete failure does not requeue the document or alter a completed handoff."""
    db = AsyncMock(spec=AsyncSession)
    session = MagicMock()
    session.__aenter__.return_value = db
    with (
        patch("tasks.knowledge_space_tasks.rls_async_session", return_value=session),
        patch("tasks.knowledge_space_tasks.assert_user_media_budget", new=AsyncMock()),
        patch.object(KnowledgeSpaceService, "process_document", side_effect=OSError("lost upload")) as process,
        patch("tasks.knowledge_space_tasks.release_attempt", return_value=owned) as release,
    ):
        error = await _process_document_async(7, 1, "queued", "retry")
        assert isinstance(error, OSError) is owned
    assert process.await_args is not None
    attempt = process.await_args.args[-1]
    assert attempt != "queued"
    release.assert_awaited_once_with(db, 1, ("queued", attempt), ANY, retry_token="retry")


@pytest.mark.parametrize("rotated", [True, False])
def test_celery_retries_only_the_persisted_token(rotated: bool) -> None:
    """A connection failure before the claim must not send an unusable retry token."""
    failure = OSError("disconnected")
    with (
        patch("tasks.knowledge_space_tasks._process_document_async") as process,
        patch.object(process_document_task, "retry", side_effect=Retry()) as retry,
        pytest.raises(Retry),
    ):
        if rotated:
            process.return_value = failure
        else:
            process.side_effect = failure
        process_document_task.run(7, 1, "queued")
    token = process.call_args.args[3]
    assert token and token != "queued"
    retry.assert_called_once_with(args=(7, 1, token if rotated else "queued"), exc=failure, countdown=60)
