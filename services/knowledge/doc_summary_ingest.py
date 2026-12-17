"""Document Summary lite ingest: extract once, store markdown, skip RAG indexing.

File uploads run asynchronously with staged progress so the UI can poll.
Paste/web/chat stay synchronous. Original binaries live only under
``doc_summary_tmp`` and are deleted after extract succeeds or fails.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Dict, Optional
from zipfile import BadZipFile

from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument
from services.knowledge.doc_summary_limits import (
    DOC_SUMMARY_MAX_FILE_BYTES,
    DocSummaryContentTooLongError,
    DocSummaryStorageConflictError,
    content_exceeds_model_input,
)
from services.knowledge.doc_summary_recovery import EXTRACT_INTERRUPTED, expire_abandoned_extracts, extract_heartbeat
from services.knowledge.doc_summary_storage import (
    build_storage_metadata,
    cache_extracted_text,
    clear_package_redis,
    delete_extracted_content,
    fetch_extracted_markdown_cached,
    new_object_id,
    store_extracted_markdown,
)
from services.knowledge.doc_summary_temp import remove_job_dir, write_upload_temp
from services.knowledge.document_cleanup import DocumentCleanup, lock_package, lock_sources
from services.knowledge.document_filenames import insert_unique_named_row
from services.knowledge.document_processor import DocumentProcessor
from services.knowledge.document_quota import ensure_space
from services.knowledge.legacy_office_convert import convert_legacy_office, is_legacy_office_mime
from services.redis.redis_distributed_lock import DistributedLock
from services.utils.error_types import DATABASE_ERRORS, FILE_IO_ERRORS, REDIS_ERRORS
from services.utils.safe_upload import safe_upload_basename
from utils.db.session_open import release_open_transaction, user_rls_session

logger = logging.getLogger(__name__)

DOC_SUMMARY_SOURCE = "doc_summary"
TEXT_SOURCE_FILE_TYPE = "text/markdown"

_STAGE_PERCENT = {
    "starting": 5,
    "converting": 20,
    "extracting": 45,
    "ocr": 55,
    "transcribing": 55,
    "storing": 85,
    "completed": 100,
    "failed": 0,
}

_DOC_SUMMARY_INGEST_ERRORS: tuple[type[Exception], ...] = (
    BadZipFile,
    ImportError,
    AttributeError,
    KeyError,
    TypeError,
    ValueError,
    RuntimeError,
    *DATABASE_ERRORS,
    *FILE_IO_ERRORS,
    *REDIS_ERRORS,
)

_IMAGE_MIMES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp"})
_AUDIO_MIME_PREFIX = "audio/"


class DocSummaryIngestService:
    """Extract-only ingest for Document Summary packages."""

    def __init__(self, db: AsyncSession, user_id: int):
        self.db = db
        self.user_id = user_id
        self.processor = DocumentProcessor()

    async def get_package(self, package_id: int) -> Optional[DocumentBatch]:
        """Fetch a package owned by this user."""
        result = await self.db.execute(
            select(DocumentBatch).where(
                and_(
                    DocumentBatch.id == package_id,
                    DocumentBatch.user_id == self.user_id,
                )
            )
        )
        return result.scalars().first()

    def is_doc_summary_package(self, package: DocumentBatch) -> bool:
        """True when the package belongs to the canvas Document Summary flow."""
        return package.source == DOC_SUMMARY_SOURCE

    async def _begin_exclusive_ingest(self, package_id: int) -> DistributedLock:
        """Acquire a short package lock and reject a second concurrent extract."""
        lock = DistributedLock(
            resource=f"doc_summary:ingest:{package_id}",
            ttl=120,
            max_retries=1,
            retry_base_delay=0.05,
        )
        acquired = await lock.acquire()
        if not acquired:
            raise ValueError("Document Summary extract already in progress")
        ready = False
        try:
            documents = await self.list_package_documents(package_id)
            if any(document.status == "processing" for document in documents):
                await expire_abandoned_extracts(self.db, owner_package=(self.user_id, package_id))
                documents = await self.list_package_documents(package_id)
                if any(document.status == "processing" for document in documents):
                    raise ValueError("Document Summary extract already in progress")
            ready = True
            return lock
        finally:
            if not ready:
                await lock.release()

    async def ingest_file(
        self,
        package_id: int,
        tmp_path: str,
        file_name: str,
        file_type: str,
        file_size: int,
    ) -> KnowledgeDocument:
        """Accept a temp upload, start async extract, return processing document.

        ``tmp_path`` is the router NamedTemporaryFile; bytes are copied into
        ``doc_summary_tmp`` and the router temp is deleted here.
        """
        package = await self.get_package(package_id)
        if not package:
            raise ValueError(f"Package {package_id} not found or access denied")
        if not self.is_doc_summary_package(package):
            raise ValueError("Package is not a Document Summary session")

        if file_size > DOC_SUMMARY_MAX_FILE_BYTES:
            raise ValueError(f"File size ({file_size} bytes) exceeds maximum ({DOC_SUMMARY_MAX_FILE_BYTES} bytes)")
        if not self.processor.is_supported(file_type):
            raise ValueError(f"Unsupported file type: {file_type}")

        safe_name = safe_upload_basename(file_name)
        source_path = Path(tmp_path)
        try:
            content = source_path.read_bytes()
        except FILE_IO_ERRORS as exc:
            raise ValueError(f"Failed to read upload: {exc}") from exc
        finally:
            try:
                source_path.unlink(missing_ok=True)
            except OSError:
                pass

        lock = await self._begin_exclusive_ingest(package_id)
        try:
            space = await ensure_space(self.db, self.user_id)
            job_dir, job_file = write_upload_temp(
                user_id=self.user_id,
                package_id=package_id,
                file_name=safe_name,
                content=content,
            )

            def _build_processing(name: str) -> KnowledgeDocument:
                return KnowledgeDocument(
                    space_id=space.id,
                    file_name=name,
                    file_path="",
                    file_type=file_type,
                    file_size=file_size,
                    status="processing",
                    processing_progress="starting",
                    processing_progress_percent=_STAGE_PERCENT["starting"],
                    batch_id=package_id,
                    doc_metadata={
                        "doc_summary_lite": True,
                        "ingest_source": "upload",
                        "temp_job_dir": str(job_dir),
                        "temp_source_path": str(job_file),
                    },
                )

            document = await insert_unique_named_row(self.db, space.id, safe_name, _build_processing)
        finally:
            await lock.release()

        await release_open_transaction(self.db)

        asyncio.create_task(
            _run_file_extract_job(
                user_id=self.user_id,
                package_id=package_id,
                document_id=document.id,
                source_path=str(job_file),
                job_dir=str(job_dir),
                file_type=file_type,
                source_filename=document.file_name,
                file_size=file_size,
            ),
            name=f"doc_summary_extract:{package_id}:{document.id}",
        )
        return document

    async def ingest_text(
        self,
        package_id: int,
        content: str,
        title: str,
        source_kind: str = "paste",
        page_url: Optional[str] = None,
        language: Optional[str] = None,
        extra_metadata: Optional[dict] = None,
    ) -> KnowledgeDocument:
        """Store pasted or fetched text as extracted markdown (no file parse)."""
        package = await self.get_package(package_id)
        if not package:
            raise ValueError(f"Package {package_id} not found or access denied")
        if not self.is_doc_summary_package(package):
            raise ValueError("Package is not a Document Summary session")

        text = (content or "").strip()
        if not text:
            raise ValueError("Cannot ingest empty content")

        safe_title = safe_upload_basename(title or source_kind or "source")
        lock = await self._begin_exclusive_ingest(package_id)
        try:
            return await self.persist_extracted(
                package_id=package_id,
                markdown=text,
                source_filename=f"{safe_title}.md",
                source_mime=TEXT_SOURCE_FILE_TYPE,
                file_size=len(text.encode("utf-8")),
                ingest_source=source_kind,
                page_url=page_url,
                language=language,
                extra_metadata=extra_metadata,
            )
        finally:
            await lock.release()

    async def list_completed_extract_candidates(
        self,
        package_id: int,
        ingest_source: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """DB-only: validate package and return completed extract metadata rows.

        Each item is ``{"document_id": int, "meta": dict}``. Callers should exit
        the RLS session before COS/Redis I/O via :meth:`read_candidates_markdown`.
        """
        package = await self.get_package(package_id)
        if not package:
            raise ValueError(f"Package {package_id} not found or access denied")
        if not self.is_doc_summary_package(package):
            raise ValueError("Package is not a Document Summary session")

        documents = await self.list_package_documents(package_id)
        candidates: list[dict[str, Any]] = []
        for document in documents:
            if document.status != "completed":
                continue
            meta = dict(document.doc_metadata or {})
            if ingest_source and meta.get("ingest_source") != ingest_source:
                continue
            meta.setdefault("source_filename", document.file_name)
            candidates.append({"document_id": int(document.id), "meta": meta})
        return candidates

    @staticmethod
    async def read_candidates_markdown(
        package_id: int,
        candidates: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]] | None:
        """Return markdown with the matching candidate metadata (no DB).

        Raises :class:`DocSummaryStorageConflictError` with ``document_id`` when
        Postgres claims a blob that is missing — callers reconcile in a short session.
        """
        for entry in candidates:
            raw_meta = entry.get("meta")
            meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
            text = await fetch_extracted_markdown_cached(package_id, meta)
            if text is not None:
                return text.strip(), meta
            if DocSummaryIngestService._metadata_claims_extract_blob(meta):
                doc_id_raw = entry.get("document_id")
                document_id = int(doc_id_raw) if doc_id_raw is not None else None
                raise DocSummaryStorageConflictError(
                    package_id=package_id,
                    object_id=str(meta.get("object_id") or "") or None,
                    document_id=document_id,
                )
        return None

    async def reconcile_conflict_document(
        self,
        package_id: int,
        document_id: int,
        object_id: str | None,
    ) -> None:
        """Only remove the same confirmed-missing reference, never its replacement."""
        if not object_id:
            raise OSError("Cannot reconcile an extract without an immutable object ID")
        try:
            package = await lock_package(self.db, self.user_id, package_id)
            if not self.is_doc_summary_package(package):
                raise ValueError("Package is not a Document Summary session")
            document = await self.db.scalar(
                select(KnowledgeDocument)
                .where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.batch_id == package_id,
                    KnowledgeDocument.status == "completed",
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not document or (document.doc_metadata or {}).get("object_id") != object_id:
                raise OSError("Document Summary source changed during read")
            await self.db.delete(document)
            await self.db.commit()
        except DATABASE_ERRORS:
            await self.db.rollback()
            raise
        logger.warning(
            "[DocSummary] Removed missing extract package=%s doc=%s object=%s", package_id, document_id, object_id
        )
        await clear_package_redis(package_id, object_id)

    async def fetch_package_extract(
        self, package_id: int, ingest_source: str | None = None
    ) -> tuple[str, dict[str, Any]] | None:
        """Read content and its metadata from the same snapshot, outside the SQL transaction."""
        candidates = await self.list_completed_extract_candidates(package_id, ingest_source)
        await release_open_transaction(self.db)
        try:
            return await self.read_candidates_markdown(package_id, candidates)
        except DocSummaryStorageConflictError as exc:
            if exc.document_id is not None:
                await self.reconcile_conflict_document(package_id, exc.document_id, exc.object_id)
            raise

    @staticmethod
    def _metadata_claims_extract_blob(meta: dict) -> bool:
        """True when PG metadata asserts a durable COS/local extract exists."""
        return bool(
            meta.get("object_id") or meta.get("cos_key") or meta.get("local_path") or meta.get("doc_summary_lite")
        )

    async def persist_extracted(
        self,
        *,
        package_id: int,
        markdown: str,
        source_filename: str,
        source_mime: str,
        file_size: int,
        ingest_source: str,
        page_url: Optional[str] = None,
        language: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        existing_document: Optional[KnowledgeDocument] = None,
    ) -> KnowledgeDocument:
        """Store extracted markdown to COS and mark the package source completed."""
        text = markdown.strip()
        if not text:
            raise ValueError("Extracted content is empty")
        if content_exceeds_model_input(len(text)):
            raise DocSummaryContentTooLongError(len(text))

        if existing_document is None:
            space_id = (await ensure_space(self.db, self.user_id)).id

            def _build_extract(name: str) -> KnowledgeDocument:
                return KnowledgeDocument(
                    space_id=space_id,
                    file_name=name,
                    file_path="",
                    file_type=source_mime,
                    file_size=file_size,
                    status="processing",
                    batch_id=package_id,
                    language=language,
                    doc_metadata={"doc_summary_lite": True, "ingest_source": ingest_source},
                )

            document = await insert_unique_named_row(
                self.db,
                space_id,
                source_filename,
                _build_extract,
            )
        else:
            document = existing_document
        document_id = document.id
        unique_name = document.file_name or source_filename

        object_id = new_object_id()
        storage_info = None
        retired: list[DocumentCleanup] = []
        try:
            # File jobs already renew through conversion, extraction and storage.
            heartbeat = extract_heartbeat(self.user_id, document_id) if existing_document is None else nullcontext()
            async with heartbeat:
                storage_info = await store_extracted_markdown(text, object_id=object_id)
            metadata = build_storage_metadata(
                object_id=object_id,
                markdown=text,
                source_filename=unique_name,
                source_mime=source_mime,
                ingest_source=ingest_source,
                page_url=page_url,
            )
            metadata = {**(extra_metadata or {}), **metadata, **storage_info}
            # Never keep temp paths on the durable metadata blob.
            metadata.pop("temp_job_dir", None)
            metadata.pop("temp_source_path", None)
            document, retired = await self._stage_replacement(package_id, document_id, ingest_source)
            document.doc_metadata = metadata
            document.file_path = ""
            document.status = "completed"
            document.processing_progress = "completed"
            document.processing_progress_percent = 100
            document.error_message = None
            await self.db.commit()
        except (*_DOC_SUMMARY_INGEST_ERRORS, asyncio.CancelledError) as exc:
            await self.db.rollback()
            restored = await self._recover_extract(package_id, document_id, storage_info, existing_document is None)
            if restored is None or isinstance(exc, asyncio.CancelledError):
                raise
            document = restored
            metadata = document.doc_metadata or {}

        for cleanup in retired:
            await cleanup.retire(self.user_id, replacing=True)

        # Async sessions retain committed attributes. No refresh or cache error
        # may trigger orphan cleanup or downgrade a durable extract.
        try:
            await cache_extracted_text(package_id, metadata["object_id"], text)
        except REDIS_ERRORS as exc:
            logger.warning("[DocSummary] Cache update failed package=%s: %s", package_id, exc)

        logger.info(
            "[DocSummary] Stored extract package=%s doc_id=%s chars=%s user=%s storage=%s",
            package_id,
            document_id,
            metadata.get("extract_char_count"),
            self.user_id,
            metadata.get("storage"),
        )
        return document

    async def _recover_extract(
        self, package_id: int, document_id: int, storage_info: dict | None, reserved: bool
    ) -> KnowledgeDocument | None:
        """A lost COMMIT acknowledgement is not proof that the blob is orphaned."""
        if storage_info:
            # Lock so an in-flight commit finishes first. If PG is unreachable,
            # leave the object in place for reconciliation.
            saved = await self.db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id, KnowledgeDocument.batch_id == package_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if saved and (saved.doc_metadata or {}).get("object_id") == storage_info["object_id"]:
                await self.db.commit()
                return saved
        if reserved:
            # Synchronous ingest has no worker to finish a stranded reservation.
            await self.db.execute(
                delete(KnowledgeDocument).where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.batch_id == package_id,
                    KnowledgeDocument.status == "processing",
                )
            )
            await self.db.commit()
        elif storage_info:
            await self.db.rollback()
        if storage_info:
            await delete_extracted_content(storage_info)
        return None

    async def _stage_replacement(
        self, package_id: int, document_id: int, ingest_source: str
    ) -> tuple[KnowledgeDocument, list[DocumentCleanup]]:
        """Publish the reservation and retire prior sources in the same SQL commit."""
        package = await lock_package(self.db, self.user_id, package_id)
        if not self.is_doc_summary_package(package):
            raise ValueError("Package is not a Document Summary session")
        existing = await lock_sources(self.db, self.user_id, package_id)
        reservation = next((row for row in existing if row.id == document_id), None)
        if not reservation or reservation.status != "processing":
            raise ValueError("Extract reservation is no longer active")
        retired = []
        for document in existing:
            if document.id == document_id:
                continue
            if ingest_source == "voice_notes" and (document.doc_metadata or {}).get("ingest_source") != ingest_source:
                continue
            if document.id > document_id:
                raise ValueError("Extract superseded by a newer source")
            retired.append(await DocumentCleanup.stage(self.db, document))
        return reservation, retired

    async def list_package_documents(self, package_id: int) -> list[KnowledgeDocument]:
        """List sources in a package (newest first)."""
        result = await self.db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.batch_id == package_id)
            .order_by(KnowledgeDocument.created_at.desc())
            .execution_options(populate_existing=True)
        )
        return list(result.scalars().all())


async def _fail_file_extract(db: AsyncSession, package_id: int, document_id: int, message: str) -> None:
    """Fail only the original still-active reservation, including on task cancellation."""
    await db.rollback()
    document = await db.get(KnowledgeDocument, document_id, with_for_update=True, populate_existing=True)
    if document is None or document.status != "processing" or document.batch_id != package_id:
        return
    document.status = "failed"
    document.processing_progress = "failed"
    document.processing_progress_percent = 0
    document.error_message = message
    meta = dict(document.doc_metadata or {})
    meta.pop("temp_job_dir", None)
    meta.pop("temp_source_path", None)
    document.doc_metadata = meta
    document.file_path = ""
    await db.commit()


async def _run_file_extract_job(
    *,
    user_id: int,
    package_id: int,
    document_id: int,
    source_path: str,
    job_dir: str,
    file_type: str,
    source_filename: str,
    file_size: int,
) -> None:
    """Background extract: convert if needed, extract, store markdown, cleanup temps."""
    try:
        async with extract_heartbeat(user_id, document_id, job_dir), user_rls_session(user_id) as db:
            service = DocSummaryIngestService(db, user_id)

            async def _progress(stage: str) -> KnowledgeDocument:
                doc = await db.get(KnowledgeDocument, document_id, with_for_update=True, populate_existing=True)
                if doc is None or doc.status != "processing" or doc.batch_id != package_id:
                    raise ValueError("Extract reservation is no longer active")
                percent = _STAGE_PERCENT.get(stage, 50)
                doc.processing_progress = stage
                doc.processing_progress_percent = percent
                await db.commit()
                return doc

            extract_path = source_path
            extract_mime = file_type
            failure: str | None = EXTRACT_INTERRUPTED
            try:
                if is_legacy_office_mime(file_type):
                    await _progress("converting")
                    convert_dir = Path(job_dir) / "converted"
                    convert_dir.mkdir(parents=True, exist_ok=True)
                    converted_path, extract_mime = await asyncio.to_thread(
                        convert_legacy_office,
                        source_path,
                        file_type,
                        str(convert_dir),
                    )
                    extract_path = converted_path

                if extract_mime in _IMAGE_MIMES or extract_mime == "application/pdf":
                    await _progress("ocr" if extract_mime in _IMAGE_MIMES else "extracting")
                elif extract_mime.startswith(_AUDIO_MIME_PREFIX):
                    await _progress("transcribing")
                else:
                    await _progress("extracting")

                await release_open_transaction(db)
                extracted = await asyncio.to_thread(
                    service.processor.extract_text,
                    extract_path,
                    extract_mime,
                )
                if not extracted or not extracted.strip():
                    raise ValueError("No text could be extracted from the file")

                document = await _progress("storing")
                await service.persist_extracted(
                    package_id=package_id,
                    markdown=extracted,
                    source_filename=source_filename,
                    source_mime=file_type,
                    file_size=file_size,
                    ingest_source="upload",
                    existing_document=document,
                )
                failure = None
            except _DOC_SUMMARY_INGEST_ERRORS as exc:
                failure = str(exc)[:500] or EXTRACT_INTERRUPTED
                logger.warning(
                    "[DocSummary] Extract failed package=%s doc=%s: %s",
                    package_id,
                    document_id,
                    exc,
                )
            finally:
                if failure is not None:
                    await _fail_file_extract(db, package_id, document_id, failure)
    finally:
        remove_job_dir(job_dir)
