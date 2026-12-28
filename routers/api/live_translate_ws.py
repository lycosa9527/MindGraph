"""
Authenticated WebSocket bridge from the canvas to DashScope Qwen3.8 LiveTranslate Flash Realtime.

Bootstrap frame (first frame only):
  {"type": "start", "source_language": "zh", "target_language": "en", ...}

Then continuous audio:
  {"type": "input_audio_buffer.append", "event_id": "...", "audio": "<base64>"}
  (alias "append")

Optional while the session is open:
  {"type": "set_target", "target_language": "fr"}
  {"type": "stop"}

stop asks DashScope for session.finish so the last utterance is translated.
All DashScope server events forwarded verbatim. Text-only output arrives as
response.text.delta fragments, then response.text.done or response.done.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
import time

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect

from services.auth.vpn_geo_enforcement import maybe_close_websocket_for_vpn_cn_geo
from services.features.live_translate_bridge import run_translate_relay, translate_error_json
from services.features.media_usage import assert_media_usage_budget, settle_audio_session_usage
from services.infrastructure.http.error_handler import (
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth.roles import is_admin
from utils.auth_ws import authenticate_websocket_user
from utils.collab_ws_origin import close_ws_if_origin_disallowed
from utils.ws_context import ws_managed_session
from utils.ws_limits import (
    DEFAULT_MAX_WS_MESSAGES_PER_SECOND,
    DEFAULT_MAX_WS_TEXT_BYTES,
    WebsocketMessageRateLimiter,
    close_websocket_quietly,
    inbound_text_exceeds_limit,
    receive_websocket_text_frame,
    safe_websocket_send_text,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_DEFAULT_SOURCE_LANG = "en"
_DEFAULT_TARGET_LANG = "en"


def _parse_start_options(start_msg: dict) -> tuple[str, str]:
    """Extract source_language and target_language from the start frame."""
    source = str(start_msg.get("source_language") or _DEFAULT_SOURCE_LANG).strip() or _DEFAULT_SOURCE_LANG
    target = str(start_msg.get("target_language") or _DEFAULT_TARGET_LANG).strip() or _DEFAULT_TARGET_LANG
    return source, target


@router.websocket("/ws/canvas-translate")
async def canvas_translate_websocket(websocket: WebSocket) -> None:
    # ── Auth before accept ───────────────────────────────────────────────────
    """Canvas translate websocket."""
    user, auth_error = await authenticate_websocket_user(websocket)
    if auth_error or user is None:
        logger.warning("[CanvasTranslate] Auth rejected: %s", auth_error)
        await close_websocket_quietly(websocket, 4001, auth_error or "Authentication failed")
        return

    if not is_admin(user):
        logger.warning("[CanvasTranslate] Non-admin access denied for user_id=%s", user.id)
        await close_websocket_quietly(websocket, 4003, "Admin access required")
        return

    if await close_ws_if_origin_disallowed(websocket, "CanvasTranslate"):
        return

    if await maybe_close_websocket_for_vpn_cn_geo(websocket):
        logger.warning("[CanvasTranslate] VPN/CN policy closed connection for user_id=%s", user.id)
        return

    await websocket.accept()

    try:
        await _canvas_translate_session(websocket, user)
    except WebSocketDisconnect:
        return
    except BACKGROUND_INFRA_ERRORS:
        logger.exception("[CanvasTranslate] Unhandled error after accept")
        await safe_websocket_send_text(websocket, translate_error_json("internal", "Translation session error"))
        await close_websocket_quietly(websocket, 1011)


async def _canvas_translate_session(websocket: WebSocket, user: object) -> None:
    """Canvas translate session."""
    rate_limiter = WebsocketMessageRateLimiter(DEFAULT_MAX_WS_MESSAGES_PER_SECOND)

    try:
        raw = await receive_websocket_text_frame(websocket)
    except WebSocketDisconnect:
        return

    if inbound_text_exceeds_limit(raw, DEFAULT_MAX_WS_TEXT_BYTES):
        await safe_websocket_send_text(websocket, translate_error_json("too_large", "Message too large"))
        await close_websocket_quietly(websocket, 1009)
        return

    try:
        start_msg = json.loads(raw)
    except json.JSONDecodeError:
        await safe_websocket_send_text(websocket, translate_error_json("invalid_json", "Invalid JSON"))
        await close_websocket_quietly(websocket, 4400)
        return

    if start_msg.get("type") != "start":
        await safe_websocket_send_text(websocket, translate_error_json("bad_start", "Expected type start"))
        await close_websocket_quietly(websocket, 4400)
        return

    if not rate_limiter.allow():
        await safe_websocket_send_text(websocket, translate_error_json("rate_limit", "Too many messages"))
        await close_websocket_quietly(websocket, 8429)
        return

    source_lang, target_lang = _parse_start_options(start_msg)

    try:
        await assert_media_usage_budget(user, "canvas_live_translate")
    except (ThinkingCoinInsufficientError, UserDailyTokenCapExceededError) as exc:
        message = str(getattr(exc, "user_message", None) or exc)
        await safe_websocket_send_text(websocket, translate_error_json("budget", message))
        await close_websocket_quietly(websocket, 4403, message[:120])
        return

    logger.info(
        "[CanvasTranslate] Relay start user_id=%s source=%s target=%s",
        getattr(user, "id", "?"),
        source_lang,
        target_lang,
    )

    started_at = time.monotonic()
    try:
        async with ws_managed_session(
            websocket,
            user_id=getattr(user, "id", 0),
            endpoint="translate",
            max_per_user_endpoint=1,
            close_error_fn=translate_error_json,
            source_language=source_lang,
            target_language=target_lang,
        ):
            await run_translate_relay(
                websocket,
                target_lang,
                rate_limiter=rate_limiter,
            )
    finally:
        await settle_audio_session_usage(
            user=user,
            request_type="canvas_live_translate",
            model_alias="qwen3-livetranslate-flash-realtime",
            started_at=started_at,
            endpoint_path="/api/ws/canvas-translate",
        )
