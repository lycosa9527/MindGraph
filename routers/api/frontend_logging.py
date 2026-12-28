"""Frontend Logging API Router.

API endpoints for frontend log collection:
- /api/frontend_log: Single log entry

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging

from fastapi import APIRouter, HTTPException, Request

from models import FrontendLogRequest
from services.monitoring.error_reporting import record_failure
from services.monitoring.frontend_noise import is_benign_frontend_noise
from services.redis.rate_limiting.redis_rate_limiter import RedisRateLimiter
from utils.auth.request_helpers import get_client_ip

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])


@router.post("/frontend_log")
async def frontend_log(req: FrontendLogRequest, request: Request):
    """
    Log single frontend message to backend console.
    Receives logs from browser and displays them in Python terminal.

    Rate limited to prevent log injection and DoS attacks.
    """
    # Rate limiting: 100 requests per minute per IP
    rate_limiter = RedisRateLimiter()

    client_ip = get_client_ip(request)
    is_allowed, count, error_msg = await rate_limiter.check_and_record(
        category="frontend_log",
        identifier=client_ip,
        max_attempts=100,  # 100 logs per minute per IP
        window_seconds=60,
    )

    if not is_allowed:
        logger.warning("Frontend log rate limit exceeded for IP %s: %s attempts", client_ip, count)
        raise HTTPException(status_code=429, detail=f"Too many log requests. {error_msg}")

    level_map = {
        "error": logging.ERROR,
        "warn": logging.WARNING,
        "info": logging.INFO,
        "debug": logging.DEBUG,
    }
    level = level_map.get(req.level.lower(), logging.INFO)

    # Create a dedicated frontend logger
    frontend_logger = logging.getLogger("frontend")
    frontend_logger.setLevel(logging.DEBUG)  # Accept all levels

    # Log message directly - Python logger will add its own timestamp
    # Don't include frontend timestamp to avoid duplication
    message = req.message

    # Security: Sanitize message to prevent log injection.
    # Strip all control characters including newlines/tabs so callers cannot
    # forge multi-line log entries or inject fake log records.
    message = "".join(char for char in message if ord(char) >= 32)
    if len(message) > 10000:
        message = message[:10000] + "... [truncated]"

    frontend_logger.log(level, "[FRONTEND] %s", message)

    if level >= logging.ERROR:
        client_component = (req.source or "browser").strip()[:128] or "browser"
        client_tags = {"client_source": req.source} if req.source else None
        if not is_benign_frontend_noise(message):
            record_failure(
                source="frontend",
                component=client_component,
                message=message,
                severity="error",
                exception_type="FrontendError",
                tags=client_tags,
            )

    return {"status": "logged"}
