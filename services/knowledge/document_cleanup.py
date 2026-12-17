"""Stage document removals in PostgreSQL; retire external data only after commit."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument, KnowledgeSpace
from services.knowledge.doc_summary_storage import clear_package_redis, delete_extracted_content
from services.knowledge.doc_summary_temp import remove_job_dir, unlink_paths
from services.knowledge.vibeflow_store import delete_document_objects
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, REDIS_ERRORS

logger = logging.getLogger(__name__)


async def lock_package(db: AsyncSession, user_id: int, package_id: int) -> DocumentBatch:
    """Fence concurrent inserts before locking the package's current sources."""
    package = await db.scalar(
        select(DocumentBatch)
        .where(DocumentBatch.id == package_id, DocumentBatch.user_id == user_id)
        .options(lazyload(DocumentBatch.documents))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not package:
        raise ValueError(f"Package {package_id} not found or access denied")
    return package


async def lock_sources(db: AsyncSession, user_id: int, package_id: int) -> list[KnowledgeDocument]:
    """Reload sources under row locks, including any edits since the initial lookup."""
    result = await db.scalars(
        select(KnowledgeDocument)
        .join(KnowledgeSpace)
        .where(KnowledgeDocument.batch_id == package_id, KnowledgeSpace.user_id == user_id)
        .order_by(KnowledgeDocument.id)
        .with_for_update(of=KnowledgeDocument)
        .execution_options(populate_existing=True)
    )
    return list(result)


@dataclass(frozen=True)
class DocumentCleanup:
    """Deletion inputs detached from the ORM before it expires or cascades rows."""

    document_id: int
    package_id: int | None
    metadata: dict[str, Any]
    paths: tuple[str, ...]

    @classmethod
    async def stage(cls, db: AsyncSession, document: KnowledgeDocument) -> "DocumentCleanup":
        """Record immutable object references and schedule the SQL delete, without committing."""
        paths = (document.file_path, *(version.file_path for version in document.versions))
        cleanup = cls(document.id, document.batch_id, dict(document.doc_metadata or {}), paths)
        await db.delete(document)
        return cleanup

    async def retire(self, user_id: int, *, replacing: bool = False) -> None:
        """Run independent best-effort cleanup after the caller's successful commit."""
        await asyncio.to_thread(unlink_paths, self.paths)
        if replacing or self.metadata.get("doc_summary_lite") or self.metadata.get("temp_job_dir"):
            await asyncio.to_thread(remove_job_dir, self.metadata.get("temp_job_dir"))
            try:
                await delete_extracted_content(self.metadata)
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.warning("Extract cleanup failed document=%s: %s", self.document_id, exc)
            if self.package_id is not None:
                try:
                    await clear_package_redis(
                        self.package_id, self.metadata.get("object_id"), clear_status=not replacing
                    )
                except REDIS_ERRORS as exc:
                    logger.warning("Extract eviction failed document=%s: %s", self.document_id, exc)
        elif self.package_id is not None:
            try:
                await asyncio.to_thread(delete_document_objects, user_id, self.package_id, self.document_id)
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.warning("OSS cleanup failed document=%s: %s", self.document_id, exc)
