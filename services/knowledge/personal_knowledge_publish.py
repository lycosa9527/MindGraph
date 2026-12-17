"""Publish one personal-knowledge file as markdown objects.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload
from sqlalchemy.orm.exc import StaleDataError

from models.domain.knowledge_space import DocumentBatch, DocumentChunk, KnowledgeDocument
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES
from services.knowledge.personal_knowledge_log import log_personal_knowledge
from services.knowledge.vibeflow_cut import build_vibeflow_pieces
from services.knowledge.vibeflow_store import (
    delete_revision,
    document_prefix,
    upload_pieces,
    vibe_owner_prefix,
)
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS

logger = logging.getLogger(__name__)


async def _set_progress(db: AsyncSession, document: KnowledgeDocument, progress: str, percent: int) -> str:
    """Fence the stage and any dirty extraction metadata before ORM autoflush."""
    source = await db.scalar(
        select(DocumentBatch.source)
        .join(KnowledgeDocument, KnowledgeDocument.batch_id == DocumentBatch.id)
        .where(
            DocumentBatch.id == document.batch_id,
            DocumentBatch.source.in_(PERSONAL_KNOWLEDGE_SOURCES),
            KnowledgeDocument.id == document.id,
            KnowledgeDocument.version == document.version,
            KnowledgeDocument.processing_task_id == document.processing_task_id,
            KnowledgeDocument.status == "processing",
        )
        .execution_options(autoflush=False)
        .with_for_update(of=KnowledgeDocument)
    )
    if source is None:
        await db.rollback()
        raise StaleDataError("Document processing attempt superseded")
    document.processing_progress = progress
    document.processing_progress_percent = percent
    await db.commit()
    return source


async def _retire(user_id: int, package_id: int, document_id: int, revision: str | None) -> None:
    """Only clean a known unreferenced revision; a storage outage must not undo publication."""
    try:
        await asyncio.to_thread(delete_revision, user_id, package_id, document_id, revision)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[PersonalKnowledge] Cleanup failed document=%s revision=%s: %s", document_id, revision, exc)


async def publish_personal_knowledge(
    db: AsyncSession,
    user_id: int,
    document: KnowledgeDocument,
    cleaned_text: str,
    structure_headings: Optional[list],
    page_info: Optional[list] = None,
) -> bool:
    """Store a personal-knowledge file as markdown objects. False for other sources."""
    if document.batch_id is None or not document.processing_task_id:
        return False
    package_id, document_id = document.batch_id, document.id
    source = await _set_progress(db, document, "splitting", 40)
    log_personal_knowledge(
        "splitting",
        user=user_id,
        package=package_id,
        document=document.id,
        file=document.file_name,
        source=source,
        chars=len(cleaned_text or ""),
        headings=len(structure_headings or []),
    )
    pieces = build_vibeflow_pieces(
        cleaned_text,
        structure_headings,
        page_info,
        user_id=user_id,
        package_id=package_id,
        document_id=document.id,
    )
    if not pieces:
        raise ValueError(f"Personal knowledge cut produced no pieces for document {document.id}")
    await _set_progress(db, document, "sending_oss", 70)
    revision = uuid4().hex
    if not await asyncio.to_thread(upload_pieces, user_id, package_id, document_id, pieces, revision):
        await _retire(user_id, package_id, document_id, revision)
        raise ValueError(f"Personal knowledge upload failed for document {document_id}")
    log_personal_knowledge(
        "embedding",
        user=user_id,
        package=package_id,
        document=document.id,
        objects=len(pieces),
        server=vibe_owner_prefix(),
        prefix=document_prefix(user_id, package_id, document.id),
    )
    original = document.file_path
    try:
        current = await db.scalar(
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.batch_id == package_id,
                KnowledgeDocument.version == document.version,
                KnowledgeDocument.file_path == original,
                KnowledgeDocument.processing_task_id == document.processing_task_id,
                KnowledgeDocument.status == "processing",
            )
            .options(lazyload("*"))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if current is None:
            raise StaleDataError("Document changed while uploading personal knowledge")
        metadata = dict(current.doc_metadata or {})
        previous = metadata.get("vibeflow_revision")
        published = bool(metadata.get("vibeflow"))
        current.doc_metadata = {
            **metadata,
            "vibeflow": True,
            "vibeflow_revision": revision,
            "local_original_removed": True,
        }
        current.chunk_count = len(pieces)
        current.status = "completed"
        current.processing_task_id = None
        current.error_message = None
        current.processing_progress = None
        current.processing_progress_percent = 100
        current.file_path = ""
        await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        await db.flush()
    except DATABASE_ERRORS:
        await db.rollback()
        await _retire(user_id, package_id, document_id, revision)
        raise
    # A lost commit reply is not proof that either revision is unreferenced.
    await db.commit()
    if published:
        await _retire(user_id, package_id, document_id, previous)
    if original:
        try:
            Path(original).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("[PersonalKnowledge] Original cleanup failed doc=%s: %s", document.id, exc)
    log_personal_knowledge(
        "completed",
        user=user_id,
        package=package_id,
        document=document.id,
        pieces=len(pieces),
    )
    return True
