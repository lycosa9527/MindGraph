"""
Graceful shutdown sequence extracted from FastAPI lifespan (modular teardown).

Ordering note: Redis pub/sub fan-out listeners stop before draining local WebSockets
so in-flight broadcasts are not enqueueing onto sockets that then receive GOING_AWAY.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from clients.dify import close_async_dify_shared_sessions
from clients.llm import close_httpx_clients
from config.database import close_db
from services.auth.sms_middleware import shutdown_sms_service
from services.infrastructure.lifecycle.lifespan_redis_integration import (
    close_redis_connection,
    stop_fanout_listeners,
)
from services.infrastructure.monitoring.health_monitor import get_health_monitor
from services.infrastructure.monitoring.process_monitor import get_process_monitor
from services.llm import llm_service
from services.mindbot.infra.http_client import close_mindbot_http_sessions
from services.mindbot.infra.redis_async import close_async_redis
from services.mindbot.infra.task_registry import drain as mindbot_task_drain
from services.mindbot.platforms.dingtalk.cards.stream_client import get_stream_manager
from services.online_collab.spec.online_collab_live_flush import (
    cancel_all_pending_live_spec_db_flushes,
)
from services.online_collab.spec.online_collab_live_spec_shutdown import (
    flush_all_live_specs_on_shutdown,
)
from services.redis.cache.redis_api_key_usage_flush import flush_api_key_usage_to_db
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.redis.redis_token_buffer import get_token_tracker
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS, REDIS_ERRORS
from services.utils.update_notifier import update_notifier
from utils.ws_session_registry import _registry as _ws_registry

if TYPE_CHECKING:
    import fastapi.applications


logger = logging.getLogger(__name__)


@dataclass
class LifespanBackgroundTasks:
    """Mutable holder for asyncio tasks spawned during lifespan startup."""

    cleanup_task: Optional[asyncio.Task] = None
    workshop_cleanup_task: Optional[asyncio.Task] = None
    session_manager_task: Optional[asyncio.Task] = None
    seminar_idle_task: Optional[asyncio.Task] = None
    worker_perf_task: Optional[asyncio.Task] = None
    worker_perf_stop: Optional[asyncio.Event] = None
    perf_sample_task: Optional[asyncio.Task] = None
    perf_sample_stop: Optional[asyncio.Event] = None
    backup_scheduler_task: Optional[asyncio.Task] = None
    abuseipdb_scheduler_task: Optional[asyncio.Task] = None
    cos_mirror_task: Optional[asyncio.Task] = None
    process_monitor_task: Optional[asyncio.Task] = None
    health_monitor_task: Optional[asyncio.Task] = None
    api_key_usage_flush_task: Optional[asyncio.Task] = None
    dify_health_poller_task: Optional[asyncio.Task] = None
    export_cleanup_task: Optional[asyncio.Task] = None
    submit_thumbnail_task: Optional[asyncio.Task] = None
    submit_thumbnail_stop: Optional[asyncio.Event] = None


async def run_lifespan_shutdown(
    *,
    fastapi_app: "fastapi.applications.FastAPI",
    is_main_worker: bool,
    holdings: LifespanBackgroundTasks,
) -> None:
    """Run the full teardown sequence formerly inline in lifespan()."""
    fastapi_app.state.is_shutting_down = True
    await asyncio.sleep(0.1)

    try:
        await mindbot_task_drain(
            timeout_s=float(os.getenv("MINDBOT_SHUTDOWN_DRAIN_TIMEOUT_S", "35")),
        )
        if is_main_worker:
            logger.info("MindBot pipeline background tasks drained")
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("MindBot task drain error: %s", exc)

    try:
        await close_async_dify_shared_sessions()
        if is_main_worker:
            logger.info("Async Dify shared HTTP sessions closed")
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("Async Dify session close error: %s", exc)

    if holdings.cleanup_task:
        holdings.cleanup_task.cancel()
        try:
            await holdings.cleanup_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("Temp image cleanup scheduler stopped")

    if holdings.export_cleanup_task:
        holdings.export_cleanup_task.cancel()
        try:
            await holdings.export_cleanup_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("Temp export cleanup scheduler stopped")

    if holdings.submit_thumbnail_stop is not None:
        holdings.submit_thumbnail_stop.set()
    if holdings.submit_thumbnail_task:
        holdings.submit_thumbnail_task.cancel()
        try:
            await holdings.submit_thumbnail_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("Homework thumbnail renderer stopped")

    if holdings.workshop_cleanup_task:
        holdings.workshop_cleanup_task.cancel()
        try:
            await holdings.workshop_cleanup_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("Workshop cleanup scheduler stopped")

    if holdings.session_manager_task:
        holdings.session_manager_task.cancel()
        try:
            await holdings.session_manager_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("Workshop session manager idle monitor stopped")

    if holdings.seminar_idle_task:
        holdings.seminar_idle_task.cancel()
        try:
            await holdings.seminar_idle_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("MindMate seminar idle monitor stopped")

    if holdings.worker_perf_stop is not None:
        holdings.worker_perf_stop.set()
    if holdings.worker_perf_task:
        holdings.worker_perf_task.cancel()
        try:
            await holdings.worker_perf_task
        except asyncio.CancelledError:
            pass

    if holdings.perf_sample_stop is not None:
        holdings.perf_sample_stop.set()
    if holdings.perf_sample_task:
        holdings.perf_sample_task.cancel()
        try:
            await holdings.perf_sample_task
        except asyncio.CancelledError:
            pass

    if holdings.backup_scheduler_task:
        holdings.backup_scheduler_task.cancel()
        try:
            await holdings.backup_scheduler_task
        except asyncio.CancelledError:
            pass

    if holdings.abuseipdb_scheduler_task:
        holdings.abuseipdb_scheduler_task.cancel()
        try:
            await holdings.abuseipdb_scheduler_task
        except asyncio.CancelledError:
            pass

    if holdings.cos_mirror_task:
        holdings.cos_mirror_task.cancel()
        try:
            await holdings.cos_mirror_task
        except asyncio.CancelledError:
            pass

    if holdings.dify_health_poller_task:
        holdings.dify_health_poller_task.cancel()
        try:
            await holdings.dify_health_poller_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.debug("[Dify Failover] Background health checks stopped")

    if holdings.process_monitor_task:
        try:
            proc_mon = get_process_monitor()
            await proc_mon.stop()
        except BACKGROUND_INFRA_ERRORS as exc:
            if is_main_worker:
                logger.warning("Failed to stop process monitor: %s", exc)
        holdings.process_monitor_task.cancel()
        try:
            await holdings.process_monitor_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.info("Process monitor stopped")

    if holdings.health_monitor_task:
        try:
            health_monitor = get_health_monitor()
            await health_monitor.stop()
        except BACKGROUND_INFRA_ERRORS as exc:
            if is_main_worker:
                logger.warning("Failed to stop health monitor: %s", exc)
        holdings.health_monitor_task.cancel()
        try:
            await holdings.health_monitor_task
        except asyncio.CancelledError:
            pass
        if is_main_worker:
            logger.info("Health monitor stopped")

    try:
        llm_service.cleanup()
        if is_main_worker:
            logger.info("LLM Service cleaned up")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to cleanup LLM Service: %s", exc)

    try:
        update_notifier.shutdown()
        if is_main_worker:
            logger.info("Update notifier flushed")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to flush update notifier: %s", exc)

    if holdings.api_key_usage_flush_task:
        holdings.api_key_usage_flush_task.cancel()
        try:
            await holdings.api_key_usage_flush_task
        except asyncio.CancelledError:
            pass

    try:
        flushed = await flush_api_key_usage_to_db()
        if is_main_worker and flushed:
            logger.info("API key usage flushed (%s key(s))", flushed)
    except (*BACKGROUND_INFRA_ERRORS, *DATABASE_ERRORS) as exc:
        if is_main_worker:
            logger.warning("Failed to flush API key usage: %s", exc)

    try:
        token_tracker = get_token_tracker()
        await token_tracker.flush()
        if is_main_worker:
            logger.info("TokenTracker flushed")
    except (*BACKGROUND_INFRA_ERRORS, *REDIS_ERRORS) as exc:
        if is_main_worker:
            logger.warning("Failed to flush TokenTracker: %s", exc)

    try:
        diagram_cache = get_diagram_cache()
        await diagram_cache.flush()
        if is_main_worker:
            logger.info("Diagram cache flushed")
    except (*BACKGROUND_INFRA_ERRORS, *REDIS_ERRORS) as exc:
        if is_main_worker:
            logger.warning("Failed to flush diagram cache: %s", exc)

    try:
        await shutdown_sms_service()
        if is_main_worker:
            logger.info("SMS service shut down")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to shutdown SMS service: %s", exc)

    try:
        await close_httpx_clients()
        if is_main_worker:
            logger.info("LLM httpx2 clients closed")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to close httpx2 clients: %s", exc)

    try:
        await cancel_all_pending_live_spec_db_flushes()
        await flush_all_live_specs_on_shutdown()
    except (*BACKGROUND_INFRA_ERRORS, *DATABASE_ERRORS) as live_flush_exc:
        if is_main_worker:
            logger.warning(
                "[LiveSpec] Shutdown flush skipped or partial: %s",
                live_flush_exc,
            )

    try:
        await close_db()
        if is_main_worker:
            logger.info("Database connections closed")
    except DATABASE_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to close database: %s", exc)

    await stop_fanout_listeners(is_main_worker)

    try:
        await _ws_registry.close_all(code=1001, reason="Server shutting down")
        await asyncio.sleep(0.5)
        if is_main_worker:
            logger.info("WebSocket sessions drained")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("WebSocket graceful drain failed: %s", exc)

    close_redis_connection(is_main_worker)

    try:
        await get_stream_manager().stop_all()
        if is_main_worker:
            logger.info("DingTalk Stream SDK clients stopped")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop DingTalk Stream SDK clients: %s", exc)

    try:
        await close_mindbot_http_sessions()
        if is_main_worker:
            logger.info("MindBot HTTP sessions closed")
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to close MindBot HTTP sessions: %s", exc)

    try:
        await close_async_redis()
        if is_main_worker:
            logger.info("MindBot async Redis client closed")
    except (*BACKGROUND_INFRA_ERRORS, *REDIS_ERRORS) as exc:
        if is_main_worker:
            logger.warning("Failed to close MindBot async Redis client: %s", exc)
