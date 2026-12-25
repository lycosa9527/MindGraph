"""
Central error collection service — persists structured errors to PostgreSQL.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from datetime import UTC, datetime

from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from models.domain.error_event import ErrorEvent, ErrorGroup
from services.admin.db_restore_gate import DatabaseRestoreInProgress, is_db_restore_in_progress
from services.monitoring.alert_dispatcher import AlertDispatcher
from services.monitoring.error_alert_config import error_collection_enabled
from services.monitoring.error_record import ErrorRecord
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from services.utils.infra_outage_log import (
    is_transient_connect_error,
    log_transient_failure,
    log_transient_recovery,
)
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_bg_tasks: set[asyncio.Task] = set()

_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|token|password|secret|authorization)\s*[:=]\s*\S+"),
    re.compile(r"\b1[3-9]\d{9}\b"),
    re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*"),
)

_MAX_MESSAGE_LEN = 4000
_MAX_STACK_LEN = 16000

_SEVERITY_RANKS = {"debug": 0, "info": 1, "warning": 2, "error": 3, "critical": 4}
_DEFAULT_SEVERITY_RANK = 3


def _fire_and_forget(coro) -> None:
    task = asyncio.create_task(coro)
    _bg_tasks.add(task)

    def _on_done(done_task: asyncio.Task) -> None:
        _bg_tasks.discard(done_task)
        if not done_task.cancelled() and done_task.exception() is not None:
            logger.debug("[ErrorCollector] background task failed: %s", done_task.exception())

    task.add_done_callback(_on_done)


def redact_sensitive_text(text: str) -> str:
    """Strip likely secrets and PII from error text."""
    if not text:
        return ""
    redacted = text
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    if len(redacted) > _MAX_STACK_LEN:
        return redacted[:_MAX_STACK_LEN] + "\n... [truncated]"
    return redacted


def compute_fingerprint(
    *,
    exception_type: str,
    component: str,
    message: str,
    stacktrace: str | None = None,
) -> str:
    """Stable fingerprint for grouping similar errors."""
    stack_hint = ""
    if stacktrace:
        lines = [line.strip() for line in stacktrace.splitlines() if line.strip()]
        frame_lines = [line for line in lines if line.startswith("File ")]
        stack_hint = "|".join(frame_lines[-3:])
    message_hint = message[:120] if message else ""
    raw = f"{exception_type}|{component}|{message_hint}|{stack_hint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _normalize_record(record: ErrorRecord) -> ErrorRecord:
    message = redact_sensitive_text(record.message)[:_MAX_MESSAGE_LEN]
    stack = redact_sensitive_text(record.stacktrace) if record.stacktrace else None
    fingerprint = record.fingerprint or compute_fingerprint(
        exception_type=record.exception_type,
        component=record.component,
        message=message,
        stacktrace=stack,
    )
    severity = record.severity.lower()
    if severity not in ("debug", "info", "warning", "error", "critical"):
        severity = "error"
    return ErrorRecord(
        source=record.source,
        component=record.component[:128],
        message=message,
        severity=severity,
        exception_type=(record.exception_type or "Error")[:256],
        stacktrace=stack,
        tags=record.tags,
        request_id=record.request_id,
        user_id=record.user_id,
        http_path=record.http_path[:512] if record.http_path else None,
        http_status=record.http_status,
        fingerprint=fingerprint,
    )


def _severity_rank_sql(column):
    return case(_SEVERITY_RANKS, value=func.lower(column), else_=_DEFAULT_SEVERITY_RANK)


async def _persist_record(record: ErrorRecord) -> int | None:
    now = datetime.now(UTC)
    async with system_rls_session() as session:
        insert_stmt = pg_insert(ErrorGroup).values(
            fingerprint=record.fingerprint or "",
            severity=record.severity,
            source=record.source,
            component=record.component,
            exception_type=record.exception_type,
            sample_message=record.message,
            occurrence_count=1,
            first_seen_at=now,
            last_seen_at=now,
        )
        excluded = insert_stmt.excluded
        upsert = insert_stmt.on_conflict_do_update(
            index_elements=[ErrorGroup.fingerprint],
            set_={
                "occurrence_count": ErrorGroup.occurrence_count + 1,
                "last_seen_at": excluded.last_seen_at,
                "sample_message": excluded.sample_message,
                "component": excluded.component,
                "exception_type": excluded.exception_type,
                "severity": case(
                    (
                        _severity_rank_sql(excluded.severity) > _severity_rank_sql(ErrorGroup.severity),
                        excluded.severity,
                    ),
                    else_=ErrorGroup.severity,
                ),
            },
        ).returning(ErrorGroup.id)
        group_id = (await session.execute(upsert)).scalar_one()

        event = ErrorEvent(
            group_id=group_id,
            fingerprint=record.fingerprint or "",
            severity=record.severity,
            source=record.source,
            component=record.component,
            exception_type=record.exception_type,
            message=record.message,
            stacktrace=record.stacktrace,
            tags=record.tags,
            request_id=record.request_id,
            user_id=record.user_id,
            http_path=record.http_path,
            http_status=record.http_status,
            created_at=now,
        )
        session.add(event)
        await session.commit()
        return event.id


async def record_error_async(record: ErrorRecord) -> int | None:
    """Persist one error event and update its group aggregate."""
    if not error_collection_enabled():
        return None
    if is_db_restore_in_progress():
        return None
    normalized = _normalize_record(record)
    try:
        event_id = await _persist_record(normalized)
    except DatabaseRestoreInProgress:
        return None
    except SQLAlchemyError as db_error:
        if is_transient_connect_error(db_error):
            log_transient_failure(
                logger,
                "error_collector.persist",
                "[ErrorCollector] Persist deferred; database unreachable",
                db_error,
            )
        else:
            logger.warning("[ErrorCollector] Failed to persist error: %s", db_error)
        return None
    except BACKGROUND_INFRA_ERRORS as infra_error:
        if is_transient_connect_error(infra_error):
            log_transient_failure(
                logger,
                "error_collector.persist",
                "[ErrorCollector] Persist deferred; database unreachable",
                infra_error,
            )
        else:
            logger.warning("[ErrorCollector] Infra error while persisting: %s", infra_error)
        return None

    log_transient_recovery(logger, "error_collector.persist", "[ErrorCollector] Persist recovered")
    if event_id is not None:
        _fire_and_forget(AlertDispatcher.evaluate_after_record(normalized, event_id))
    return event_id


def record_error(record: ErrorRecord) -> None:
    """Schedule async persistence (safe from sync or async callers)."""
    if not error_collection_enabled():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.debug("[ErrorCollector] No running loop; skipping error record")
        return
    if loop.is_running():
        _fire_and_forget(record_error_async(record))


class ErrorCollectorService:
    """Facade for error collection hooks."""

    @staticmethod
    def enabled() -> bool:
        """Return whether error collection is active."""
        return error_collection_enabled()

    @staticmethod
    def record(record: ErrorRecord) -> None:
        """Enqueue an error for async persistence."""
        record_error(record)

    @staticmethod
    async def record_async(record: ErrorRecord) -> int | None:
        """Persist an error and return the new event id."""
        return await record_error_async(record)
