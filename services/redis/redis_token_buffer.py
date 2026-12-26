"""Redis token buffer module.

Shared token usage buffer using Redis Streams. Collects token usage records
from all workers and flushes to database periodically. Features: shared stream
across all workers (no data loss on worker crash), consumer-group delivery for
at-least-once processing, periodic batch flush to database, graceful fallback
to per-worker memory buffer. Key schema: tokens:stream -> Redis Stream,
tokens:stats -> hash of total_written, total_dropped, batches.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import os
import threading
import time
from datetime import UTC, datetime
from typing import Any, Awaitable, Dict, List, Optional, Tuple, cast

import orjson
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import check_disk_space
from config.settings import config
from models.domain.token_usage import TokenUsage
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import _RedisCapabilities, is_redis_available
from services.teacher_usage_stats import compute_and_upsert_user_usage_stats_async
from services.redis.cache.redis_user_daily_token import record_tracked_daily_tokens
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from services.utils.infra_outage_log import (
    log_database_loop_failure,
    log_retryable_infra_warning,
    log_transient_recovery,
)
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
_FLUSH_OUTAGE_KEY = "token_buffer.flush"
_STREAM_OUTAGE_KEY = "token_buffer.stream_read"
_DB_OUTAGE_KEY = "token_buffer.database"

# Redis keys sourced from central registry.
STREAM_KEY = _keys.TOKENS_STREAM
STATS_KEY = _keys.TOKENS_STATS
DEAD_LETTER_KEY = _keys.TOKENS_DEAD_LETTER
CONSUMER_GROUP = "token_flush_workers"
CONSUMER_NAME = f"worker_{os.getpid()}"

# Configuration from environment
BATCH_SIZE = int(os.getenv("TOKEN_TRACKER_BATCH_SIZE", "1000"))
BATCH_INTERVAL = float(os.getenv("TOKEN_TRACKER_BATCH_INTERVAL", "300"))  # 5 minutes
MAX_BUFFER_SIZE = int(os.getenv("TOKEN_TRACKER_MAX_BUFFER_SIZE", "10000"))
WORKER_CHECK_INTERVAL = 30.0  # Check every 30 seconds
# Full batches flushed back to back per tick, so the worker drains faster than
# producers can reach MAX_BUFFER_SIZE between ticks.
MAX_DRAIN_BATCHES = max(1, MAX_BUFFER_SIZE // max(1, BATCH_SIZE))
SHUTDOWN_FLUSH_TIMEOUT = float(os.getenv("TOKEN_TRACKER_SHUTDOWN_FLUSH_TIMEOUT", "20"))
# Hard cap on the underlying Redis Stream so a long DB outage cannot grow Redis
# memory unbounded. ``MAXLEN ~`` (approximate trimming) keeps the cost O(1).
STREAM_HARD_CAP = MAX_BUFFER_SIZE * 5
# Redis 8.6+ XADD IDMPAUTO requires a producer id (see redis-py ``idmpauto=``), not
# ``id="IDMPAUTO"``. Override if multiple deployments must not share idempotency scope.
_TOKEN_BUFFER_IDMP_PRODUCER_ID = os.getenv("TOKEN_BUFFER_IDMP_PRODUCER_ID", "mindgraph-token-buffer")
_INSERT_STMT = (
    pg_insert(TokenUsage)
    .on_conflict_do_nothing(index_elements=["stream_entry_id"])
    .returning(TokenUsage.stream_entry_id)
)


def token_model_display_name(model_alias: str) -> str:
    """Name stored on a usage row. Canvas choices use the env model id."""
    if model_alias == "express":
        return config.EXPRESS_MODEL or model_alias
    if model_alias == "deepseek":
        return config.DEEPSEEK_MODEL or model_alias
    if model_alias in ("kimi", "glm"):
        return config.GLM_FLASH_MODEL or model_alias
    if model_alias == "doubao21":
        return config.DOUBAO_MODEL or model_alias
    if model_alias == "qwen3.8-flash":
        return config.QWEN_FLASH_MODEL or model_alias
    if model_alias == "qwen3-max":
        return config.QWEN_MAX_MODEL or model_alias
    return RedisTokenBuffer.MODEL_NAME_MAP.get(model_alias, model_alias)


def _as_db_row(record: Dict[str, Any], stream_entry_id: Optional[str]) -> Dict[str, Any]:
    """Turn a buffered record (``created_at`` as ISO text) into ``token_usage`` insert values."""
    row = dict(record)
    created_at = row.get("created_at")
    if isinstance(created_at, str):
        row["created_at"] = datetime.fromisoformat(created_at)
    row["stream_entry_id"] = stream_entry_id
    return row


class RedisTokenBuffer:
    """
    Redis-based token usage buffer.

    Collects token usage records in Redis (shared across all workers)
    and flushes them to database in batches for persistent storage.

    This solves the per-worker buffer problem where worker crashes
    could lose buffered data.
    """

    # Display names for aliases that are not the canvas env model ids.
    MODEL_NAME_MAP = {
        "qwen": "qwen3.8-flash",
        "qwen-turbo": "qwen3.8-flash",
        "qwen-plus": "qwen3.8-flash",
        "qwen3.6-flash": "qwen3.6-flash",
        "qwen3.7-flash": "qwen3.7-flash",
        "qwen3.8-flash": "qwen3.8-flash",
        "qwen3.7-plus": "qwen3.7-plus",
        "deepseek": "deepseek-v4.1-flash",
        "doubao": "doubao-1-5-pro-32k",
        "dify": "dify-mindmate",
        "fun-asr-realtime": "fun-asr-realtime",
        "tencent-asr-v2": "tencent-asr-v2",
    }

    def __init__(self):
        """init  ."""
        self._enabled = os.getenv("TOKEN_TRACKER_ENABLED", "true").lower() == "true"
        self._worker_task: Optional[asyncio.Task] = None
        self._claim_cursor = "0-0"
        self._shutting_down = False
        self._last_flush_time = time.time()

        # In-memory fallback buffer
        self._memory_buffer: List[Dict[str, Any]] = []
        self._memory_lock = threading.Lock()

        # Local stats
        self._total_written = 0
        self._total_dropped = 0
        self._total_batches = 0

        if self._enabled:
            logger.info(
                "[TokenBuffer] Initialized: batch_size=%s, interval=%s s, max_buffer=%s",
                BATCH_SIZE,
                BATCH_INTERVAL,
                MAX_BUFFER_SIZE,
            )
        else:
            logger.info("[TokenBuffer] Disabled via TOKEN_TRACKER_ENABLED=false")

    def _use_redis(self) -> bool:
        """Check if Redis should be used."""
        return is_redis_available()

    async def _ensure_stream_group(self) -> bool:
        """Create the consumer group on the stream if it does not exist yet."""
        if not self._use_redis():
            return False
        try:
            redis = get_async_redis()
            await redis.xgroup_create(STREAM_KEY, CONSUMER_GROUP, id="0", mkstream=True)
            logger.debug(
                "[TokenBuffer] Consumer group '%s' created on stream '%s'",
                CONSUMER_GROUP,
                STREAM_KEY,
            )
        except REDIS_ERRORS as exc:
            if "BUSYGROUP" not in str(exc):
                logger.warning("[TokenBuffer] Could not create consumer group: %s", exc)
                return False
        self._claim_cursor = "0-0"
        return True

    def _ensure_worker_started(self) -> None:
        """Start background flush worker if not already running.

        The consumer-group bootstrap is awaited inside the worker coroutine so
        we do not need to block the caller while the first XGROUP CREATE goes
        out on the wire.
        """
        if self._shutting_down or not self._enabled:
            return
        if self._worker_task and not self._worker_task.done():
            return

        try:
            loop = asyncio.get_running_loop()
            self._worker_task = loop.create_task(self._flush_worker())
            self._last_flush_time = time.time()
            logger.debug("[TokenBuffer] Background flush worker started")
        except RuntimeError:
            pass

    async def _flush_worker(self):
        """Background worker that periodically flushes buffer to database."""
        logger.debug("[TokenBuffer] Flush worker started")

        if self._use_redis():
            await self._ensure_stream_group()

        while not self._shutting_down:
            try:
                await asyncio.sleep(WORKER_CHECK_INTERVAL)

                if self._shutting_down:
                    break

                buffer_size = await self._get_buffer_size()
                time_since_flush = time.time() - self._last_flush_time

                should_flush = False
                flush_reason = ""

                if buffer_size >= MAX_BUFFER_SIZE:
                    should_flush = True
                    flush_reason = f"max buffer ({buffer_size} >= {MAX_BUFFER_SIZE})"
                elif buffer_size >= BATCH_SIZE:
                    should_flush = True
                    flush_reason = f"batch size ({buffer_size} >= {BATCH_SIZE})"
                elif time_since_flush >= BATCH_INTERVAL and buffer_size > 0:
                    should_flush = True
                    flush_reason = f"interval ({time_since_flush:.0f}s >= {BATCH_INTERVAL}s)"

                if should_flush:
                    logger.debug("[TokenBuffer] Flush triggered: %s", flush_reason)
                    await self._drain(MAX_DRAIN_BATCHES)

            except asyncio.CancelledError:
                logger.debug("[TokenBuffer] Flush worker cancelled")
                break
            except REDIS_ERRORS + DATABASE_ERRORS as e:
                log_database_loop_failure(
                    logger,
                    _FLUSH_OUTAGE_KEY,
                    "[TokenBuffer] Flush deferred; infrastructure unreachable",
                    "[TokenBuffer] Flush worker error",
                    e,
                )
                await asyncio.sleep(5)
            else:
                log_transient_recovery(logger, _FLUSH_OUTAGE_KEY, "[TokenBuffer] Flush recovered")

        logger.debug("[TokenBuffer] Flush worker stopped")

    async def _drain(self, max_batches: int) -> None:
        """Flush full batches back to back until the buffer is short or a write fails."""
        for _ in range(max_batches):
            if await self._flush_buffer() < BATCH_SIZE:
                return

    async def _get_buffer_size(self) -> int:
        """Get current buffer size (stream length plus the in-process fallback list)."""
        stream_len = 0
        if self._use_redis():
            try:
                redis = get_async_redis()
                stream_len = int(await redis.xlen(STREAM_KEY) or 0)
            except REDIS_ERRORS as exc:
                logger.debug("Token buffer stream length check failed: %s", exc)

        with self._memory_lock:
            return stream_len + len(self._memory_buffer)

    def _requeue_memory_records(self, records: List[Dict[str, Any]]) -> None:
        """Put fallback records back at the head of the in-process list after a failed write."""
        if not records:
            return
        with self._memory_lock:
            self._memory_buffer = records + self._memory_buffer

    async def _flush_buffer(self) -> int:
        """Write one batch to the database, then acknowledge its stream entries.

        Returns the number of records consumed (written or dead-lettered); 0 when
        the batch was empty or the database was unavailable. Stream entries from
        a failed write stay pending for redelivery, and fallback records go back
        to the in-process list.
        """
        if not self._enabled:
            return 0
        if not check_disk_space(required_mb=50):
            logger.error("[TokenBuffer] Insufficient disk space - flush deferred")
            return 0

        tuples = await self._pop_records(BATCH_SIZE)
        if not tuples:
            return 0
        records = [r for _, r in tuples]
        start_time = time.time()

        committed = False
        try:
            async with system_rls_session() as db:
                rejected_ids, inserted = await self._insert_records(db, records)
                committed = True
                # Replays after a missed ACK are consumed, but not counted as new writes.
                written = [r for eid, r in tuples if eid in inserted and id(r) not in rejected_ids]
                await self._ack_records([eid for eid, r in tuples if eid is not None and id(r) not in rejected_ids])
                await self._reject_records(tuples, rejected_ids)

                self._total_written += len(written)
                self._total_batches += 1
                self._last_flush_time = time.time()
                await self._update_stats(len(written))

                logger.info(
                    "[TokenBuffer] Wrote %s records (%s tokens) in %.1fms | Total: %s",
                    len(written),
                    sum(r.get("total_tokens", 0) for r in written),
                    (time.time() - start_time) * 1000,
                    self._total_written,
                )

                user_ids = {uid for r in written for uid in (r.get("user_id"),) if isinstance(uid, int)}
                for uid in user_ids:
                    await compute_and_upsert_user_usage_stats_async(uid, db)
                log_transient_recovery(logger, _DB_OUTAGE_KEY, "[TokenBuffer] Database recovered")
        except DATABASE_ERRORS as exc:
            if not committed:
                log_retryable_infra_warning(
                    logger,
                    _DB_OUTAGE_KEY,
                    "[TokenBuffer] Database unreachable, batch left pending",
                    "[TokenBuffer] Database unavailable, batch left pending: %s",
                    exc,
                    exc,
                    unexpected_level=logging.ERROR,
                )
                return 0
            logger.warning("[TokenBuffer] Post-commit processing failed: %s", exc)
        finally:
            # Also cover cancellation, session creation and failed transaction cleanup.
            if not committed:
                self._requeue_memory_records([r for eid, r in tuples if eid is None])

        return len(tuples)

    @staticmethod
    async def _insert_records(db: AsyncSession, records: List[Dict[str, Any]]) -> tuple[set[int], set[str | None]]:
        """Return rejected object IDs and inserted stream IDs (None for fallback rows).

        When the batch fails on row data, each row is retried in its own savepoint
        so one bad record cannot block the rest. Only data and constraint errors
        indicate a bad row; schema, permission and infrastructure failures retry.
        """
        rejected: set[int] = set()
        inserted: set[str | None] = set()
        try:
            async with db.begin_nested():
                result = await db.execute(_INSERT_STMT, records)
            inserted.update(result.scalars())
        except (DataError, IntegrityError) as exc:
            if exc.connection_invalidated:
                raise
            logger.warning("[TokenBuffer] Batch rejected, isolating bad rows: %s", exc)
            for record in records:
                try:
                    async with db.begin_nested():
                        result = await db.execute(_INSERT_STMT, [record])
                    inserted.update(result.scalars())
                except (DataError, IntegrityError) as row_exc:
                    if row_exc.connection_invalidated:
                        raise
                    logger.error("[TokenBuffer] Row rejected by database: %s", row_exc)
                    rejected.add(id(record))
        await db.commit()
        return rejected, inserted

    async def _reject_records(self, tuples: List[Tuple], rejected_ids: set[int]) -> None:
        """Dead-letter rejected stream rows; count rejected fallback rows as dropped."""
        dead: List[Tuple[Any, str]] = []
        for entry_id, record in tuples:
            if id(record) not in rejected_ids:
                continue
            if entry_id is None:
                self._total_dropped += 1
                continue
            payload = {k: v for k, v in record.items() if k != "stream_entry_id"}
            dead.append((entry_id, orjson.dumps(payload).decode()))
        await self._dead_letter(dead)

    async def _pop_records(self, count: int) -> List[Tuple]:
        """
        Read up to count records from the stream via consumer group.

        Returns a list of (entry_id, parsed_record) tuples so that the caller
        can acknowledge after a successful DB write.  The plain-list fallback
        path returns tuples of (None, record) for a uniform interface.

        block=None means non-blocking: if there are no new entries we get an
        empty result immediately.  Using block=0 would block the thread
        indefinitely when the stream is empty, freezing the flush worker.

        Fallback records written while Redis was failing are drained first, so
        they reach the database once Redis recovers instead of waiting for a
        restart that would lose them.
        """
        with self._memory_lock:
            if self._memory_buffer:
                batch = self._memory_buffer[:count]
                self._memory_buffer = self._memory_buffer[count:]
                return [(None, _as_db_row(r, None)) for r in batch]

        if not self._use_redis():
            return []
        try:
            try:
                raw_entries = await self._read_stream_batch(count)
            except REDIS_ERRORS as exc:
                # Redis may have recovered after worker startup or lost the group.
                if "NOGROUP" not in str(exc) or not await self._ensure_stream_group():
                    raise
                raw_entries = await self._read_stream_batch(count)
        except REDIS_ERRORS as exc:
            log_retryable_infra_warning(
                logger,
                _STREAM_OUTAGE_KEY,
                "[TokenBuffer] Redis stream read deferred; Redis unreachable",
                "[TokenBuffer] Redis stream read failed: %s: %s",
                exc,
                type(exc).__name__,
                exc,
                unexpected_level=logging.ERROR,
            )
            return []
        log_transient_recovery(logger, _STREAM_OUTAGE_KEY, "[TokenBuffer] Redis stream recovered")

        records = []
        poison: List[Tuple[Any, str]] = []
        for raw_id, fields in raw_entries:
            if raw_id is None:
                continue
            entry_id = raw_id.decode("ascii") if isinstance(raw_id, bytes) else raw_id
            data = (fields.get("data") or fields.get(b"data") or "") if fields else ""
            try:
                payload = orjson.loads(data)
                if not isinstance(payload, dict) or not payload:
                    raise ValueError("expected a nonempty token record")
                record = _as_db_row(payload, entry_id)
                records.append((entry_id, record))
            except (TypeError, ValueError) as exc:
                logger.warning("[TokenBuffer] Dead-lettering unparseable stream entry %s: %s", entry_id, exc)
                poison.append((entry_id, data))

        if poison:
            await self._dead_letter(poison)
        return records

    async def _read_stream_batch(self, count: int) -> list[tuple[str | bytes | None, Any]]:
        """Resume scanning pending entries, then fill the batch with new deliveries."""
        redis = get_async_redis()
        raw_entries: list[tuple[str | bytes | None, Any]] = []
        try:
            pending = await redis.xautoclaim(
                STREAM_KEY,
                CONSUMER_GROUP,
                CONSUMER_NAME,
                min_idle_time=60000,
                start_id=self._claim_cursor,
                count=count,
            )
            if pending:
                self._claim_cursor = pending[0]
                raw_entries.extend(pending[1])
        except REDIS_ERRORS as exc:
            if "NOGROUP" in str(exc):
                raise
            logger.warning("[TokenBuffer] Unable to reclaim pending stream entries: %s", exc)

        remaining = count - len(raw_entries)
        if remaining > 0:
            new_entries = await redis.xreadgroup(
                CONSUMER_GROUP, CONSUMER_NAME, {STREAM_KEY: ">"}, count=remaining, block=None
            )
            if isinstance(new_entries, dict):
                # Legacy RESP3 wraps the entries once; unified redis-py returns them directly.
                for entries in new_entries.values():
                    if entries and isinstance(entries[0], list):
                        entries = entries[0]
                    for item in entries:
                        if isinstance(item, tuple):
                            raw_entries.append((item[0], item[1]))
            elif new_entries:
                raw_entries.extend(new_entries[0][1])
        return raw_entries

    async def _ack_records(self, entry_ids: List[str]) -> None:
        """Acknowledge successfully processed stream entries so they are removed."""
        if not entry_ids:
            return
        try:
            redis = get_async_redis()
            async with redis.pipeline(transaction=True) as pipe:
                pipe.xack(STREAM_KEY, CONSUMER_GROUP, *entry_ids)
                pipe.xdel(STREAM_KEY, *entry_ids)
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.warning("[TokenBuffer] Stream ack failed: %s", exc)

    async def _dead_letter(self, entries: List[Tuple[Any, str]]) -> None:
        """Copy ``(entry_id, data)`` pairs to the capped dead-letter stream, then acknowledge them."""
        if not entries:
            return
        try:
            redis = get_async_redis()
            async with redis.pipeline(transaction=False) as pipe:
                for entry_id, data in entries:
                    pipe.xadd(
                        DEAD_LETTER_KEY,
                        {"source_id": str(entry_id), "data": data},
                        maxlen=STREAM_HARD_CAP,
                        approximate=True,
                    )
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.error("[TokenBuffer] Dead-letter write failed, leaving entries pending: %s", exc)
            return
        await self._ack_records([eid for eid, _ in entries])

    async def _update_stats(self, count: int) -> None:
        """Update Redis stats (HINCRBY in a pipeline)."""
        if not self._use_redis():
            return
        try:
            redis = get_async_redis()
            async with redis.pipeline(transaction=False) as pipe:
                pipe.hincrby(STATS_KEY, "total_written", count)
                pipe.hincrby(STATS_KEY, "total_batches", 1)
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.debug("Token buffer stats update failed: %s", exc)

    async def track_usage(
        self,
        model_alias: str,
        input_tokens: int,
        output_tokens: int,
        total_tokens: Optional[int] = None,
        request_type: str = "diagram_generation",
        diagram_type: Optional[str] = None,
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        api_key_id: Optional[int] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        endpoint_path: Optional[str] = None,
        response_time: Optional[float] = None,
        success: bool = True,
        model_provider: Optional[str] = None,
        **kwargs: Any,
    ) -> bool:
        """
        Track token usage (non-blocking, batched).

        Records are added to a shared Redis buffer and flushed to
        database periodically.

        Returns:
            True if added to buffer, False if disabled or overflow
        """
        if not self._enabled:
            return False

        try:
            self._ensure_worker_started()

            # Calculate total tokens if not provided
            if total_tokens is None:
                total_tokens = input_tokens + output_tokens

            model_name = token_model_display_name(model_alias)
            recorded_provider = (model_provider or "").strip() or None

            # Build record
            if kwargs:
                logger.debug("[TokenBuffer] Extra kwargs ignored: %s", list(kwargs.keys()))
            record = {
                "user_id": user_id,
                "organization_id": organization_id,
                "api_key_id": api_key_id,
                "session_id": session_id or f"session_{os.urandom(8).hex()}",
                "conversation_id": conversation_id,
                "model_provider": recorded_provider,
                "model_name": model_name,
                "model_alias": model_alias,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "input_cost": 0.0,
                "output_cost": 0.0,
                "total_cost": 0.0,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "success": success,
                "response_time": response_time,
                "created_at": datetime.now(UTC).isoformat(),
            }

            pushed = await self._push_record(record)
            if pushed and success and user_id is not None:
                await record_tracked_daily_tokens(user_id, total_tokens)
            return pushed

        except REDIS_ERRORS as e:
            logger.error("[TokenBuffer] Failed to buffer record: %s", e)
            return False

    async def _push_record(self, record: Dict) -> bool:
        """Push record to the Redis stream (XADD).

        On Redis 8.6+ the app enforces a compatible redis (redis-py) at startup, so
        the stream uses IDMPAUTO (``idmpauto=`` + ``id="*"``) when
        :attr:`_RedisCapabilities.idmpauto` is set. On older servers this flag is
        false and a standard ``XADD`` with autogenerated ids is used.

        ``STREAM_HARD_CAP`` is applied with ``MAXLEN ~`` (approximate trim).
        """
        if self._use_redis():
            try:
                redis = get_async_redis()
                current_size = int(await redis.xlen(STREAM_KEY) or 0)
                if current_size >= MAX_BUFFER_SIZE:
                    self._total_dropped += 1
                    logger.warning("[TokenBuffer] Buffer overflow! Dropping record.")
                    return False

                payload = cast(Any, {"data": orjson.dumps(record)})
                if _RedisCapabilities.idmpauto:
                    await redis.xadd(
                        STREAM_KEY,
                        payload,
                        id="*",
                        idmpauto=_TOKEN_BUFFER_IDMP_PRODUCER_ID,
                        maxlen=STREAM_HARD_CAP,
                        approximate=True,
                    )
                else:
                    await redis.xadd(
                        STREAM_KEY,
                        payload,
                        maxlen=STREAM_HARD_CAP,
                        approximate=True,
                    )
                return True
            except REDIS_ERRORS as exc:
                logger.error("[TokenBuffer] Redis push failed: %s", exc)

        with self._memory_lock:
            if len(self._memory_buffer) >= MAX_BUFFER_SIZE:
                self._total_dropped += 1
                return False
            self._memory_buffer.append(record)
            return True

    async def flush(self):
        """Manually flush pending records (called on shutdown)."""
        if not self._enabled:
            return

        self._shutting_down = True

        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

        deadline = time.monotonic() + SHUTDOWN_FLUSH_TIMEOUT
        while time.monotonic() < deadline:
            if await self._flush_buffer() == 0:
                break

        logger.info(
            "[TokenBuffer] Shutdown complete. Total written: %s, dropped: %s",
            self._total_written,
            self._total_dropped,
        )

    async def get_stats(self) -> Dict[str, Any]:
        """Get buffer statistics."""
        stats = {
            "enabled": self._enabled,
            "buffer_size": await self._get_buffer_size(),
            "total_written": self._total_written,
            "total_dropped": self._total_dropped,
            "total_batches": self._total_batches,
            "storage": "redis_stream" if self._use_redis() else "memory",
            "config": {
                "batch_size": BATCH_SIZE,
                "batch_interval": BATCH_INTERVAL,
                "max_buffer_size": MAX_BUFFER_SIZE,
            },
        }

        if self._use_redis():
            try:
                redis = get_async_redis()
                redis_stats = await cast(Awaitable[Dict[str, str]], redis.hgetall(STATS_KEY))
                if redis_stats:
                    stats["redis_total_written"] = int(redis_stats.get("total_written", 0))
                    stats["redis_total_batches"] = int(redis_stats.get("total_batches", 0))
                stats["stream_length"] = int(await redis.xlen(STREAM_KEY) or 0)
            except REDIS_ERRORS as exc:
                logger.debug("Token buffer stats retrieval failed: %s", exc)

        return stats


class _TokenBufferHolder:
    """Holder for singleton token buffer instance."""

    _instance: Optional[RedisTokenBuffer] = None

    @classmethod
    def get_instance(cls) -> RedisTokenBuffer:
        """Get or create the singleton instance."""
        if cls._instance is None:
            cls._instance = RedisTokenBuffer()
        return cls._instance


def get_token_buffer() -> RedisTokenBuffer:
    """Get or create global token buffer instance."""
    return _TokenBufferHolder.get_instance()


# Alias for backwards compatibility
def get_token_tracker() -> RedisTokenBuffer:
    """Alias for get_token_buffer (backwards compatibility)."""
    return get_token_buffer()
