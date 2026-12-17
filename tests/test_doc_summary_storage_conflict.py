"""PG ↔ COS conflict handling for Document Summary extracts."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument
from routers.api.doc_summary.session import resolve_owned_extracted
from services.knowledge import doc_summary_storage as storage
from services.knowledge.doc_summary_ingest import DocSummaryIngestService
from services.knowledge.doc_summary_limits import (
    DOC_SUMMARY_STORAGE_CONFLICT_CODE,
    DocSummaryStorageConflictError,
    storage_conflict_detail,
)
from services.utils import tencent_cos_client as cos
from services.redis import redis_async_ops
from tests.isolated_redis import isolated_redis


def _document() -> KnowledgeDocument:
    return KnowledgeDocument(
        id=9,
        batch_id=5,
        file_name="a.md",
        status="completed",
        doc_metadata={"doc_summary_lite": True, "storage": "cos", "object_id": "abc123", "cos_key": "abc123.md"},
    )


@pytest.mark.asyncio
async def test_late_cache_fill_and_eviction_do_not_cross_objects() -> None:
    """Overlapping reads and pre-upgrade keys cannot substitute one document for another."""
    async with isolated_redis() as redis:
        await redis.set("doc_summary:pkg:5:text", "legacy")
        with (
            patch.object(redis_async_ops, "get_async_redis", return_value=redis),
            patch.object(redis_async_ops, "_is_redis_available", return_value=True),
            patch.object(storage, "fetch_extracted_markdown", side_effect=["new", "uncached"]) as fetch,
        ):
            await storage.cache_extracted_text(5, "A", "old")
            assert await storage.fetch_extracted_markdown_cached(5, {"object_id": "B"}) == "new"
            await storage.cache_extracted_text(5, "A", "late")
            assert await storage.fetch_extracted_markdown_cached(5, {"object_id": "B"}) == "new"
            await storage.clear_package_redis(5, "A", clear_status=False)
            assert not await redis.exists("doc_summary:pkg:5:text:A")
            assert await redis.ttl("doc_summary:pkg:5:text:B") > 0
            assert await storage.fetch_extracted_markdown_cached(5, {"object_id": "B"}) == "new"
            assert await storage.fetch_extracted_markdown_cached(5, {"local_path": "file"}) == "uncached"
            assert fetch.await_count == 2


@pytest.mark.asyncio
async def test_fetch_reconciles_missing_blob_and_raises_conflict() -> None:
    """Completed PG row with missing COS/local blob is cleared for the owner."""
    db = AsyncMock(spec=AsyncSession)
    db.in_transaction.return_value = False
    service = DocSummaryIngestService(db, user_id=7)
    package = DocumentBatch(id=5, source="doc_summary", user_id=7)
    document = _document()
    db.scalar.side_effect = [package, document]
    client = MagicMock()
    client.get_object.side_effect = FileNotFoundError()
    with (
        patch.object(service, "get_package", return_value=package),
        patch.object(service, "list_package_documents", return_value=[document]),
        patch.object(cos, "get_cos_client", return_value=client),
        patch.object(cos, "_is_missing_cos_object", return_value=True),
        patch.object(storage.AsyncRedisOps, "get", return_value=None),
        patch.object(storage.AsyncRedisOps, "delete") as evict,
    ):
        with pytest.raises(DocSummaryStorageConflictError) as exc_info:
            await service.fetch_package_extract(5)

    assert exc_info.value.package_id == 5
    assert exc_info.value.object_id == "abc123"
    db.delete.assert_awaited_once_with(document)
    db.commit.assert_awaited_once()
    assert evict.await_count == 2
    client.delete_object.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "unavailable", "empty", "invalid"])
async def test_unreadable_extract_is_retryable_and_non_destructive(failure: str) -> None:
    """Transient failures, empty content and invalid UTF-8 must never trigger reconciliation."""
    db = AsyncMock(spec=AsyncSession)
    db.in_transaction.return_value = False
    package = DocumentBatch(id=5, source="doc_summary", user_id=7)
    client = MagicMock()
    if failure == "timeout":
        client.get_object.side_effect = TimeoutError("read timed out")
    else:
        body = client.get_object.return_value["Body"].get_raw_stream.return_value
        body.read.return_value = b"\xff" if failure == "invalid" else b""
    with (
        patch("routers.api.doc_summary.session.KnowledgePackageService.get_package", return_value=package),
        patch.object(DocSummaryIngestService, "get_package", return_value=package),
        patch.object(DocSummaryIngestService, "list_package_documents", return_value=[_document()]),
        patch.object(cos, "get_cos_client", return_value=None if failure == "unavailable" else client),
        patch.object(storage.AsyncRedisOps, "get", return_value=None),
        patch.object(storage.AsyncRedisOps, "delete") as evict,
        pytest.raises(HTTPException) as error,
    ):
        await resolve_owned_extracted(db=db, user_id=7, package_id=5)
    assert error.value.status_code == 503
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()
    evict.assert_not_awaited()
    client.delete_object.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("changed", [True, False])
async def test_reconcile_rejects_replaced_or_unrelated_document(changed: bool) -> None:
    """A stale miss must not delete a newer object or a row outside the package."""
    db = AsyncMock(spec=AsyncSession)
    db.scalar.side_effect = [DocumentBatch(id=5, source="doc_summary"), _document() if changed else None]
    service = DocSummaryIngestService(db, user_id=7)
    with pytest.raises(OSError, match="changed"):
        await service.reconcile_conflict_document(5, 9, "old-id")
    db.rollback.assert_awaited_once()
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_persist_deletes_orphan_blob_when_commit_fails() -> None:
    """COS upload rolled back when Postgres commit fails after store."""
    db = MagicMock()
    db.commit = AsyncMock(side_effect=RuntimeError("db down"))
    db.rollback = AsyncMock()
    db.scalar = AsyncMock(return_value=None)
    service = DocSummaryIngestService(db, user_id=7)
    existing = KnowledgeDocument(
        id=1,
        file_name="a.md",
        batch_id=5,
        doc_metadata={},
        file_path="",
        status="processing",
        processing_progress=None,
        processing_progress_percent=0,
        error_message=None,
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(service, "_stage_replacement", AsyncMock(return_value=(existing, [])))
        store = AsyncMock(
            return_value={
                "storage": "cos",
                "object_id": "obj1",
                "cos_key": "documents/mindgraph/obj1.md",
            }
        )
        delete_extracted = AsyncMock()
        monkeypatch.setattr(
            "services.knowledge.doc_summary_ingest.store_extracted_markdown",
            store,
        )
        monkeypatch.setattr(
            "services.knowledge.doc_summary_ingest.delete_extracted_content",
            delete_extracted,
        )
        monkeypatch.setattr(
            "services.knowledge.doc_summary_ingest.build_storage_metadata",
            MagicMock(
                return_value={
                    "storage": "cos",
                    "object_id": "obj1",
                    "cos_key": "documents/mindgraph/obj1.md",
                    "extract_char_count": 5,
                }
            ),
        )
        monkeypatch.setattr(
            "services.knowledge.doc_summary_ingest.new_object_id",
            MagicMock(return_value="obj1"),
        )
        with pytest.raises(RuntimeError, match="db down"):
            await service.persist_extracted(
                package_id=5,
                markdown="hello",
                source_filename="a.md",
                source_mime="text/markdown",
                file_size=5,
                ingest_source="paste",
                existing_document=existing,
            )

    assert db.rollback.await_count == 2
    delete_extracted.assert_awaited_once()
    assert delete_extracted.await_args is not None
    deleted_meta = delete_extracted.await_args.args[0]
    assert deleted_meta["object_id"] == "obj1"
    assert deleted_meta["cos_key"] == "documents/mindgraph/obj1.md"


def test_storage_conflict_detail_code() -> None:
    """API detail uses the stable conflict code for FE notifications."""
    detail = storage_conflict_detail(package_id=3, object_id="x")
    assert detail["code"] == DOC_SUMMARY_STORAGE_CONFLICT_CODE
    assert detail["package_id"] == 3
    assert detail["object_id"] == "x"
