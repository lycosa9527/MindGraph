"""Claim documents independently and undo unaccepted Celery submissions."""

import asyncio
import logging
from collections.abc import Callable
from uuid import uuid4

from celery.exceptions import CeleryError
from kombu.exceptions import KombuError
from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument, KnowledgeSpace
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS, REDIS_ERRORS

logger = logging.getLogger(__name__)
DISPATCH_ERRORS = (KombuError, CeleryError, *REDIS_ERRORS, *BACKGROUND_INFRA_ERRORS)


def personal_packages(user_id: int) -> Select[int]:
    """Only these owned folders have an indexer. Summary and legacy rows stay untouched."""
    return select(DocumentBatch.id).where(
        DocumentBatch.user_id == user_id,
        DocumentBatch.name.is_not(None),
        DocumentBatch.source.in_(PERSONAL_KNOWLEDGE_SOURCES),
    )


async def release_attempt(
    db: AsyncSession,
    document_id: int,
    tokens: tuple[str, ...],
    error: Exception,
    *,
    retry_token: str | None = None,
) -> bool:
    """Give only the failed attempt's row to its retry. A lost commit reply may mean success."""
    await db.rollback()
    released = await db.scalar(
        update(KnowledgeDocument)
        .where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.processing_task_id.in_(tokens),
            KnowledgeDocument.status == "processing",
        )
        .values(
            status="processing" if retry_token else "failed",
            processing_task_id=retry_token,
            processing_progress="queued" if retry_token else None,
            processing_progress_percent=0,
            error_message=None if retry_token else str(error),
        )
        .returning(KnowledgeDocument.id)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return released is not None


async def dispatch_documents(
    db: AsyncSession,
    user_id: int,
    document_ids: list[int],
    submit: Callable[[int, int, str], object],
    *,
    reindex: bool = False,
) -> list[int]:
    """Return accepted IDs only. A rollback expires ORM rows, so use scalar inputs."""
    accepted: list[int] = []
    owned_space = select(KnowledgeSpace.id).where(KnowledgeSpace.user_id == user_id)
    for document_id in dict.fromkeys(document_ids):
        token = uuid4().hex
        target = (
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.space_id.in_(owned_space),
                KnowledgeDocument.batch_id.in_(personal_packages(user_id)),
            )
            .execution_options(synchronize_session=False)
        )
        try:
            claim = await db.execute(
                target.where(
                    KnowledgeDocument.status.in_(("completed",) if reindex else ("pending", "failed")),
                    KnowledgeDocument.file_path != "",
                )
                .values(
                    status="processing",
                    processing_task_id=token,
                    processing_progress="queued",
                    processing_progress_percent=0,
                    error_message=None,
                )
                .returning(KnowledgeDocument.id)
            )
            claimed = claim.scalar_one_or_none()
            await db.commit()
            if claimed is None:
                continue

            try:
                await asyncio.to_thread(submit, user_id, document_id, token)
            except DISPATCH_ERRORS as exc:
                logger.warning("[KnowledgeSpace] Dispatch failed doc=%s: %s", document_id, exc)
                # A broker timeout can race an accepted task. Never revert a
                # worker's progress or a subsequent claim of the same row.
                await db.execute(
                    target.where(
                        KnowledgeDocument.status == "processing",
                        KnowledgeDocument.processing_progress == "queued",
                        KnowledgeDocument.processing_task_id == token,
                    ).values(
                        status="completed" if reindex else "failed",
                        processing_task_id=None,
                        processing_progress=None,
                        processing_progress_percent=100 if reindex else 0,
                        error_message=None if reindex else "Document dispatch failed. Please retry.",
                    )
                )
                await db.commit()
                continue
            accepted.append(document_id)
            logger.info("[KnowledgeSpace] Queued user=%s document=%s", user_id, document_id)
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.error("[KnowledgeSpace] Queue state write failed doc=%s: %s", document_id, exc)
    return accepted
