"""File staging and transaction boundaries for personal knowledge uploads.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.knowledge_space import KnowledgeDocument
from services.knowledge.doc_summary_temp import unlink_paths
from services.utils.error_types import DATABASE_ERRORS

logger = logging.getLogger(__name__)


@asynccontextmanager
async def upload_transaction(db: AsyncSession, directory: Path) -> AsyncIterator[list[Path]]:
    """Commit only complete sources. Never unlink on an ambiguous COMMIT response."""
    staged: list[Path] = []
    try:
        directory.mkdir(parents=True, exist_ok=True)
        yield staged
        await db.flush()
    except (*DATABASE_ERRORS, asyncio.CancelledError):
        await db.rollback()
        await asyncio.to_thread(unlink_paths, staged)
        raise
    try:
        await db.commit()
    except DATABASE_ERRORS:
        await db.rollback()
        logger.warning("Upload commit outcome uncertain; retaining staged files: %s", staged)
        raise


async def stage_upload(document: KnowledgeDocument, source: Path | bytes, directory: Path, staged: list[Path]) -> None:
    """Use a unique destination even when a previous request lost its commit reply."""
    target = directory / f"{uuid4().hex}{Path(document.file_name).suffix}"
    staged.append(target)

    def store() -> int:
        if isinstance(source, bytes):
            target.write_bytes(source)
        else:
            shutil.move(source, target)
        return target.stat().st_size

    if await asyncio.to_thread(store) != document.file_size:
        raise OSError("Staged document size does not match the upload")
    document.file_path = str(target)
