"""Knowledge Space Background Tasks.

Celery tasks for async document processing.
Personal folders are published as markdown objects. No local vector server.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
from uuid import uuid4

from config.celery import celery_app
from services.features.media_usage import (
    assert_user_media_budget,
    track_knowledge_media_usage,
)
from services.infrastructure.http.error_handler import LLMServiceError
from services.knowledge.document_dispatch import release_attempt
from services.knowledge.knowledge_space_service import KnowledgeSpaceService
from services.knowledge.package_wiki_compiler import compile_package_wiki
from services.knowledge.personal_knowledge_log import (
    bind_personal_knowledge_task,
    reset_personal_knowledge_task,
)
from services.monitoring.error_reporting import record_exception_from_celery
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS
from utils.db.rls_context import RlsContext, rls_async_session

logger = logging.getLogger(__name__)


async def _process_document_async(
    user_id: int, document_id: int, claim: str, retry_token: str | None
) -> Exception | None:
    """Rotate the claim on start and on retry so duplicate deliveries cannot join an attempt."""
    attempt = uuid4().hex
    async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
        try:
            await assert_user_media_budget(user_id, None, "knowledge_ocr")
            async with track_knowledge_media_usage(
                user_id=user_id,
                organization_id=None,
                endpoint_path="/internal/knowledge-ingest",
            ):
                await KnowledgeSpaceService(db, user_id).process_document(document_id, claim, attempt)
        except (LLMServiceError, *DATABASE_ERRORS, *BACKGROUND_INFRA_ERRORS) as exc:
            if await release_attempt(db, document_id, (claim, attempt), exc, retry_token=retry_token):
                return exc
            logger.info("[KnowledgeSpaceTask] Ignoring obsolete attempt document=%s", document_id)
    return None


@celery_app.task(name="knowledge_space.process_document", bind=True, max_retries=3)
def process_document_task(self, user_id: int, document_id: int, claim: str):
    """Run an owned document claim; a retry never adopts a newer document revision."""
    retry_token = uuid4().hex if self.request.retries < self.max_retries else None
    log_token = bind_personal_knowledge_task(str(self.request.id or ""))
    # A failure opening the DB session has not rotated the queued claim yet.
    failure = None
    try:
        failure = asyncio.run(_process_document_async(user_id, document_id, claim, retry_token))
        if failure is not None:
            raise failure
    except DATABASE_ERRORS + BACKGROUND_INFRA_ERRORS as exc:
        logger.exception("[KnowledgeSpaceTask] Processing failed user=%s document=%s", user_id, document_id)
        if retry_token:
            raise self.retry(
                args=(user_id, document_id, retry_token if failure else claim),
                exc=exc,
                countdown=60 * (2**self.request.retries),
            ) from exc
        record_exception_from_celery(
            source="background",
            component="KnowledgeSpaceTask",
            exc=exc,
            tags={"document_id": document_id, "user_id": user_id, "task": "process_document"},
        )
        raise
    finally:
        reset_personal_knowledge_task(log_token)


async def _compile_package_wiki_async(user_id: int, package_id: int, document_id: int) -> None:
    """Compile/update the File Center package wiki for a freshly indexed source."""
    async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
        await compile_package_wiki(db, user_id, package_id, document_id)


@celery_app.task(name="knowledge_space.compile_package_wiki", bind=True, max_retries=2)
def compile_package_wiki_task(self, user_id: int, package_id: int, document_id: int):
    """Compile the File Center package wiki after a source is indexed (v2a, opt-in).

    Best-effort: the wiki is an additive layer over chunk RAG, so failures are
    logged and retried a couple of times but never surfaced to the user.
    """
    try:
        asyncio.run(_compile_package_wiki_async(user_id, package_id, document_id))
    except DATABASE_ERRORS + BACKGROUND_INFRA_ERRORS as e:
        logger.warning(
            "[KnowledgeSpaceTask] Wiki compile failed for package=%s doc=%s: %s",
            package_id,
            document_id,
            e,
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=60 * (2**self.request.retries))
