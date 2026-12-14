"""Document versioning helper functions.

Extracted from knowledge_space_service.py to reduce complexity.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import hashlib
import logging
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import List
from uuid import uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import (
    DocumentVersion,
    KnowledgeDocument,
    KnowledgeSpace,
)
from services.knowledge.document_dispatch import personal_packages, release_attempt
from services.knowledge.document_processor import get_document_processor
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS

logger = logging.getLogger(__name__)


def _file_hash(source: Path) -> str:
    """Match existing document hashes without loading entire files into memory."""
    with source.open("rb") as stream:
        return hashlib.file_digest(stream, "md5").hexdigest()


async def stage_revision(
    db: AsyncSession,
    user_id: int,
    document: KnowledgeDocument,
    storage_dir: Path,
    source: Path,
    process: Callable[[int, str, str], Awaitable[bool]],
    *,
    name: str,
    file_type: str,
    rollback: bool = False,
) -> None:
    """Switch pointers in one commit, leaving previous bytes intact even on rollback."""
    if document.status == "processing":
        raise ValueError("Document is already processing")
    content_hash = await asyncio.to_thread(_file_hash, source)
    if not rollback and document.status == "completed" and document.last_updated_hash == content_hash:
        return

    document_id = document.id
    claim = uuid4().hex
    user_dir = storage_dir / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    destination = user_dir / f"{document_id}_{uuid4().hex}{Path(name).suffix}"
    version = None
    try:
        # Published personal files intentionally have no local original. An
        # empty path means no snapshot, never the current working directory.
        if document.file_path and Path(document.file_path).is_file():
            previous = Path(document.file_path)
            # Legacy records sometimes used the incoming version number.
            number = max([document.version, *(v.version_number + 1 for v in document.versions)])
            version = DocumentVersion(
                document_id=document_id,
                version_number=number,
                file_path=str(previous),
                file_hash=await asyncio.to_thread(_file_hash, previous),
                chunk_count=document.chunk_count or 0,
                created_by=user_id,
            )
            db.add(version)
        await asyncio.to_thread(shutil.copyfile, source, destination)
        document.file_name = name
        document.file_type = file_type
        document.file_size = destination.stat().st_size
        document.file_path = str(destination)
        document.last_updated_hash = content_hash
        document.version += 1
        document.status = "processing"
        document.processing_task_id = claim
        document.processing_progress = "rollback" if rollback else "updating"
        document.processing_progress_percent = 0
        document.error_message = None
        await db.flush()
    except DATABASE_ERRORS:
        await db.rollback()
        destination.unlink(missing_ok=True)
        raise

    try:
        await db.commit()
    except DATABASE_ERRORS:
        # A lost acknowledgement can mean the new pointer is already durable.
        await db.rollback()
        raise

    attempt = uuid4().hex
    try:
        if not await process(document_id, claim, attempt):
            raise ValueError("Document revision superseded")
    except DATABASE_ERRORS + BACKGROUND_INFRA_ERRORS as exc:
        released = await release_attempt(db, document_id, (claim, attempt), exc)
        if released and isinstance(exc, (ValueError, OSError)):
            await db.refresh(document)
            return
        raise
    if version is not None:
        version.change_summary = {"added": document.chunk_count or 0, "updated": 0, "deleted": 0}
        await db.commit()


async def rollback_document(
    db: AsyncSession,
    user_id: int,
    document_id: int,
    version_number: int,
    storage_dir: Path,
    reindex_chunks_func: Callable[[int, str, str], Awaitable[bool]],
) -> KnowledgeDocument:
    """
    Rollback document to a previous version.

    Args:
        db: Async database session
        user_id: User ID
        document_id: Document ID
        version_number: Version number to rollback to
        storage_dir: Storage directory path
        reindex_chunks_func: Async function to reindex chunks

    Returns:
        Rolled back KnowledgeDocument instance
    """
    result = await db.execute(
        select(KnowledgeDocument)
        .join(KnowledgeSpace)
        .where(
            KnowledgeDocument.id == document_id,
            KnowledgeSpace.user_id == user_id,
            KnowledgeDocument.batch_id.in_(personal_packages(user_id)),
        )
        .with_for_update(of=KnowledgeDocument)
        .execution_options(populate_existing=True)
    )
    document = result.scalars().first()

    if not document:
        raise ValueError(f"Document {document_id} not found or access denied")

    result = await db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_number == version_number,
        )
    )
    version = result.scalars().first()

    if not version:
        raise ValueError(f"Version {version_number} not found for document {document_id}")

    source = Path(version.file_path)
    if not source.is_file():
        raise ValueError(f"Version file not found: {version.file_path}")

    await stage_revision(
        db,
        user_id,
        document,
        storage_dir,
        source,
        reindex_chunks_func,
        name=str(Path(document.file_name).with_suffix(source.suffix)),
        file_type=get_document_processor().get_file_type(str(source)),
        rollback=True,
    )
    logger.info("[KnowledgeSpace] Restored document %s version %s", document_id, version_number)
    return document


async def get_document_versions(db: AsyncSession, user_id: int, document_id: int) -> List[DocumentVersion]:
    """
    Get all versions for a document.

    Args:
        db: Async database session
        user_id: User ID
        document_id: Document ID

    Returns:
        List of DocumentVersion instances
    """
    result = await db.execute(
        select(KnowledgeDocument)
        .join(KnowledgeSpace)
        .where(and_(KnowledgeDocument.id == document_id, KnowledgeSpace.user_id == user_id))
    )
    document = result.scalars().first()

    if not document:
        raise ValueError(f"Document {document_id} not found or access denied")

    result = await db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
    )
    return list(result.scalars().all())
