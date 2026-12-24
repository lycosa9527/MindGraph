"""
Redis and WebSocket fan-out listener wiring for application lifespan.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import os

from config.settings import config
from services.diagram_shares.fanout_listener import (
    await_diagram_share_fanout_listener_stopped,
    start_diagram_share_fanout_listener,
    stop_diagram_share_fanout_listener,
)
from services.features.mindmate_seminar.face_chat_files import clear_face_chat_locks_after_restart
from services.features.slides_remote.wake_listener import (
    await_slides_remote_wake_listener_stopped,
    start_slides_remote_wake_listener,
    stop_slides_remote_wake_listener,
)
from services.features.training.wake_listener import (
    await_training_remote_wake_listener_stopped,
    start_training_remote_wake_listener,
    stop_training_remote_wake_listener,
)
from services.features.ws_pg_notify_fanout import stop_pg_notify_listener
from services.features.ws_redis_fanout_listener import (
    await_ws_fanout_listener_stopped,
    start_ws_fanout_listener,
    stop_ws_fanout_listener,
)
from services.infrastructure.monitoring.critical_alert import CriticalAlertService
from services.infrastructure.process.fatal_process_exit import fatal_startup_exit
from services.infrastructure.security.abuseipdb_service import (
    warm_sismember_cache_ttl_snapshot,
)
from services.infrastructure.security.ip_reputation_env_snapshot import (
    log_ip_reputation_startup_summary,
    warm_ip_reputation_env_snapshot,
)
from services.infrastructure.sync.env_reload_fanout import (
    await_env_reload_listener_stopped,
    start_env_reload_listener,
    stop_env_reload_listener,
)
from services.kitty.infra.control.kitty_control_listener import (
    await_kitty_control_listener_stopped,
    start_kitty_control_listener,
    stop_kitty_control_listener,
)
from services.kitty.infra.control.kitty_control_secret import warmup_kitty_control_secret_async
from services.kitty.infra.guards.kitty_production_guards import (
    KittyProductionGuardError,
    validate_kitty_production_guards,
)
from services.online_collab.redis import online_collab_redis_health as collab_redis_health
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import RedisStartupError, close_redis_sync, init_redis_sync
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, REDIS_ERRORS
from services.workbuddy.command_ack import configure_command_ack_relay
from services.workbuddy.command_ack_relay import publish_command_ack_relay

logger = logging.getLogger(__name__)


class CollabProductionGuardError(RuntimeError):
    """Raised when required production collab security settings are missing."""


def _env_truthy(name: str, default: str = "0") -> bool:
    """Env truthy."""
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _validate_collab_production_guards() -> None:
    """Validate collab production guards."""
    if os.getenv("ENVIRONMENT", "production").strip().lower() != "production":
        return

    required = {
        "COLLAB_WS_ALLOWED_ORIGINS": os.getenv("COLLAB_WS_ALLOWED_ORIGINS", ""),
        "COLLAB_FANOUT_ORIGIN_SECRET": os.getenv("COLLAB_FANOUT_ORIGIN_SECRET", ""),
    }
    missing = [name for name, value in required.items() if not value.strip()]
    if not missing:
        return

    message = "Missing required production collaboration settings: " + ", ".join(missing)
    logger.critical("[LIFESPAN] %s", message)
    if _env_truthy("COLLAB_STRICT_PROD_GUARDS", "1"):
        raise CollabProductionGuardError(message)


async def lifespan_init_redis_phase(is_main_worker: bool) -> None:
    """Initialize Redis and start the WS fan-out subscriber in the running loop."""
    if is_main_worker:
        logger.debug("[LIFESPAN] Initializing Redis...")
    try:
        init_redis_sync()
        _validate_collab_production_guards()
        if config.FEATURE_KITTY_WS_ENABLED:
            try:
                await warmup_kitty_control_secret_async()
                if is_main_worker:
                    logger.debug("[LIFESPAN] Kitty control secret cache warmed")
            except RuntimeError as kitty_secret_exc:
                if is_main_worker:
                    logger.warning(
                        "[LIFESPAN] Kitty control secret warmup failed: %s",
                        kitty_secret_exc,
                    )
        validate_kitty_production_guards()
        warm_ip_reputation_env_snapshot()
        warm_sismember_cache_ttl_snapshot()
        if is_main_worker:
            log_ip_reputation_startup_summary()
        if is_main_worker:
            logger.debug("Redis initialized successfully")
        await clear_face_chat_locks_after_restart()
        loop = asyncio.get_running_loop()
        try:
            start_ws_fanout_listener(loop)
        except BACKGROUND_INFRA_ERRORS as ws_fan_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] WebSocket Redis fan-out listener: %s",
                    ws_fan_exc,
                )
        configure_command_ack_relay(publish=publish_command_ack_relay)
        try:
            start_kitty_control_listener(loop)
        except BACKGROUND_INFRA_ERRORS as kitty_fan_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] Kitty control Redis listener: %s",
                    kitty_fan_exc,
                )
        try:
            start_slides_remote_wake_listener(loop)
        except BACKGROUND_INFRA_ERRORS as slides_wake_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] Slide-remote wake Redis listener: %s",
                    slides_wake_exc,
                )
        try:
            start_diagram_share_fanout_listener(loop)
        except BACKGROUND_INFRA_ERRORS as share_fan_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] Diagram-share Redis listener: %s",
                    share_fan_exc,
                )
        try:
            start_training_remote_wake_listener(loop)
        except BACKGROUND_INFRA_ERRORS as training_wake_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] Training-remote wake Redis listener: %s",
                    training_wake_exc,
                )
        try:
            start_env_reload_listener(loop)
        except BACKGROUND_INFRA_ERRORS as env_reload_exc:
            if is_main_worker:
                logger.warning(
                    "[LIFESPAN] Env reload Redis listener: %s",
                    env_reload_exc,
                )
        if is_main_worker:
            try:
                redis_async = get_async_redis()
                await collab_redis_health.check_online_collab_redis_version(redis_async)
                await collab_redis_health.check_online_collab_redis_durability(redis_async)
            except (*BACKGROUND_INFRA_ERRORS, *REDIS_ERRORS) as health_exc:
                logger.warning(
                    "[LIFESPAN] Workshop Redis durability check skipped: %s",
                    health_exc,
                )
    except (RedisStartupError, CollabProductionGuardError, KittyProductionGuardError) as exc:
        if isinstance(exc, KittyProductionGuardError):
            component = "KittyConfig"
        elif isinstance(exc, CollabProductionGuardError):
            component = "CollabConfig"
        else:
            component = "Redis"
        try:
            CriticalAlertService.send_startup_failure_alert_sync(
                component=component,
                error_message=f"{component} startup failed: {str(exc)}",
                details=(
                    "Application cannot start until required production configuration is present."
                    if isinstance(exc, (CollabProductionGuardError, KittyProductionGuardError))
                    else "Application cannot start without Redis. Check Redis connection and configuration."
                ),
            )
        except BACKGROUND_INFRA_ERRORS as alert_error:
            logger.error("Failed to record startup failure: %s", alert_error)
        logger.error("Application startup failed. Exiting.")
        fatal_startup_exit(1)


async def stop_fanout_listeners(is_main_worker: bool) -> None:
    """Stop Redis pub/sub and PG NOTIFY fanout listeners during shutdown."""
    try:
        stop_ws_fanout_listener()
        await await_ws_fanout_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop WebSocket fan-out listener: %s", exc)
    try:
        stop_kitty_control_listener()
        await await_kitty_control_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop Kitty control listener: %s", exc)
    try:
        stop_slides_remote_wake_listener()
        await await_slides_remote_wake_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop slide-remote wake listener: %s", exc)
    try:
        stop_diagram_share_fanout_listener()
        await await_diagram_share_fanout_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop diagram-share listener: %s", exc)
    try:
        stop_training_remote_wake_listener()
        await await_training_remote_wake_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop training-remote wake listener: %s", exc)
    try:
        stop_env_reload_listener()
        await await_env_reload_listener_stopped(timeout=5.0)
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop env reload listener: %s", exc)
    try:
        stop_pg_notify_listener()
    except BACKGROUND_INFRA_ERRORS as exc:
        if is_main_worker:
            logger.warning("Failed to stop PG NOTIFY listener: %s", exc)


def close_redis_connection(is_main_worker: bool) -> None:
    """Close the global sync Redis client."""
    try:
        close_redis_sync()
        if is_main_worker:
            logger.info("Redis connection closed")
    except (*BACKGROUND_INFRA_ERRORS, *REDIS_ERRORS) as exc:
        if is_main_worker:
            logger.warning("Failed to close Redis: %s", exc)
