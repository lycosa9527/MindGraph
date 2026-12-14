"""Recover abandoned extract and indexing reservations using PostgreSQL activity timestamps."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument, KnowledgeSpace
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES
from services.utils.error_types import DATABASE_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

EXTRACT_INTERRUPTED = "Extraction interrupted. Please retry."
_EXTRACT_TIMEOUT = timedelta(minutes=15)
_HEARTBEAT_SECONDS = 60


async def expire_abandoned_extracts(db: AsyncSession, *, owner_package: tuple[int, int] | None = None) -> int:
    """Fail stale reservations, never the previous completed extract or a regular RAG task."""
    cutoff = datetime.now(UTC).replace(tzinfo=None) - _EXTRACT_TIMEOUT
    candidates = (
        select(KnowledgeDocument.id)
        .join(DocumentBatch, DocumentBatch.id == KnowledgeDocument.batch_id)
        .join(KnowledgeSpace, KnowledgeSpace.id == KnowledgeDocument.space_id)
        .where(
            DocumentBatch.source == "doc_summary",
            KnowledgeSpace.user_id == DocumentBatch.user_id,
            KnowledgeDocument.file_path == "",
            KnowledgeDocument.status == "processing",
            KnowledgeDocument.updated_at < cutoff,
        )
        .with_for_update(of=KnowledgeDocument, skip_locked=True)
    )
    if owner_package:
        user_id, package_id = owner_package
        candidates = candidates.where(DocumentBatch.user_id == user_id, DocumentBatch.id == package_id)
    else:
        candidates = candidates.order_by(KnowledgeDocument.updated_at).limit(200)
    result = await db.execute(
        update(KnowledgeDocument)
        .where(KnowledgeDocument.id.in_(candidates))
        .values(
            status="failed",
            processing_progress="failed",
            processing_progress_percent=0,
            error_message=EXTRACT_INTERRUPTED,
        )
        .returning(KnowledgeDocument.id)
        .execution_options(synchronize_session=False)
    )
    expired = list(result.scalars())
    await db.commit()
    if expired:
        logger.warning("[DocSummary] Released abandoned extract reservations: %s", expired)
    return len(expired)


async def expire_abandoned_indexing(db: AsyncSession) -> int:
    """Release stalled submissions and dead workers without touching a published manifest."""
    candidates = (
        select(KnowledgeDocument.id)
        .join(DocumentBatch, DocumentBatch.id == KnowledgeDocument.batch_id)
        .join(KnowledgeSpace, KnowledgeSpace.id == KnowledgeDocument.space_id)
        .where(
            DocumentBatch.source.in_(PERSONAL_KNOWLEDGE_SOURCES),
            DocumentBatch.name.is_not(None),
            KnowledgeSpace.user_id == DocumentBatch.user_id,
            KnowledgeDocument.file_path != "",
            KnowledgeDocument.status == "processing",
            KnowledgeDocument.updated_at < datetime.now(UTC).replace(tzinfo=None) - _EXTRACT_TIMEOUT,
        )
        .order_by(KnowledgeDocument.updated_at)
        .limit(200)
        .with_for_update(of=KnowledgeDocument, skip_locked=True)
    )
    expired = list(
        await db.scalars(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.id.in_(candidates))
            .values(
                status="failed",
                processing_task_id=None,
                processing_progress=None,
                processing_progress_percent=0,
                error_message="Indexing interrupted. Please retry.",
            )
            .returning(KnowledgeDocument.id)
            .execution_options(synchronize_session=False)
        )
    )
    await db.commit()
    if expired:
        logger.warning("[PersonalKnowledge] Released abandoned indexing claims: %s", expired)
    return len(expired)


async def _heartbeat(user_id: int, document_id: int, job_dir: str | None, attempt: str | None) -> None:
    """Renew in separate short transactions, never on the extraction session."""
    while True:
        await asyncio.sleep(_HEARTBEAT_SECONDS)
        try:
            async with user_rls_session(user_id) as db:
                alive = await db.scalar(
                    update(KnowledgeDocument)
                    .where(
                        KnowledgeDocument.id == document_id,
                        KnowledgeDocument.status == "processing",
                        KnowledgeDocument.processing_task_id == attempt,
                    )
                    .values(updated_at=datetime.now(UTC).replace(tzinfo=None))
                    .returning(KnowledgeDocument.id)
                )
                await db.commit()
            if alive is None:
                return
            # The temp sweeper tracks directory mtime, not the individual files.
            if job_dir is not None:
                await asyncio.to_thread(os.utime, job_dir, None)
        except DATABASE_ERRORS as exc:
            logger.warning("[DocSummary] Heartbeat failed document=%s: %s", document_id, exc)


@asynccontextmanager
async def extract_heartbeat(
    user_id: int, document_id: int, job_dir: str | None = None, *, attempt: str | None = None
) -> AsyncIterator[None]:
    """Keep long OCR, audio and storage operations alive until their owner exits."""
    task = asyncio.create_task(_heartbeat(user_id, document_id, job_dir, attempt))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
