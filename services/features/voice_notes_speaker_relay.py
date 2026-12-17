"""Voice Notes speaker relay: Tencent ASR with live speaker ids.

DashScope Fun-ASR realtime does not return speaker ids. A browser session that
asks for diarization is relayed here. The engine is ``16k_zh_en_speaker_2.0``
(fallback ``16k_zh_en_speaker``). Each snapshot sentence keeps ``speaker_id``.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from typing import Any, Optional

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from models.domain.auth import User
from services.features.tencent_asr_v2 import TencentAsrV2Client
from services.features.tencent_asr_v2_errors import (
    TencentAsrClassifiedError,
    TencentAsrHandshakeError,
)
from services.features.tencent_asr_v2_sentences import TencentAsrSentence, snapshot_browser_payload
from services.features.voice_notes_usage import VOICE_NOTES_SPEAKER_MODEL_ALIAS, settle_voice_notes_usage
from services.utils.error_types import LLM_PIPELINE_ERRORS
from utils.ws_limits import (
    DEFAULT_MAX_WS_TEXT_BYTES,
    WebsocketMessageRateLimiter,
    inbound_text_exceeds_limit,
    receive_websocket_text_frame,
    safe_websocket_send_text,
)

logger = logging.getLogger(__name__)

ASR_CONFIG_USER_MESSAGE = "Speech service is not configured"
ASR_UPSTREAM_USER_MESSAGE = "Could not connect to speech service"
ASR_RELAY_USER_MESSAGE = "Speech relay error"


def _final_transcript_chars(sentences: list[TencentAsrSentence]) -> int:
    """Count committed sentence characters for usage settle."""
    return sum(len(item.text) for item in sentences if item.is_final)


async def run_voice_notes_speaker_relay(
    client_ws: WebSocket,
    *,
    user: Optional[User] = None,
    speaker_context_id: str = "",
    rate_limiter: Optional[WebsocketMessageRateLimiter] = None,
    max_inbound_text_bytes: int = DEFAULT_MAX_WS_TEXT_BYTES,
) -> None:
    """Relay browser PCM to Tencent ASR and forward speaker-labeled snapshots."""
    client: Optional[TencentAsrV2Client] = None
    stopped_emitted = False
    pcm_bytes = 0
    transcript_chars = 0
    started_at = time.monotonic()
    session_ok = True
    provider_failed = False
    active_context = speaker_context_id

    async def emit(payload: dict[str, Any]) -> None:
        await safe_websocket_send_text(client_ws, json.dumps(payload))

    async def on_snapshot(sentences: list[TencentAsrSentence]) -> None:
        nonlocal transcript_chars, active_context
        transcript_chars = _final_transcript_chars(sentences)
        if client is not None and client.speaker_context_id:
            active_context = client.speaker_context_id
        await emit(snapshot_browser_payload(sentences, active_context))

    async def on_provider_error(classified: TencentAsrClassifiedError) -> None:
        nonlocal session_ok, provider_failed
        session_ok = False
        provider_failed = True
        logger.warning("[VoiceNotesASR] Speaker engine error: %s", classified.message)
        await emit({"type": "error", "code": "upstream", "message": ASR_RELAY_USER_MESSAGE})

    async def emit_stopped() -> None:
        nonlocal stopped_emitted
        if stopped_emitted:
            return
        stopped_emitted = True
        await emit({"type": "stopped"})

    logger.debug(
        "[VoiceNotesASR] Tencent speaker relay speaker_context=%s",
        bool(speaker_context_id),
    )

    try:
        client = TencentAsrV2Client(
            on_snapshot=on_snapshot,
            on_error=on_provider_error,
            speaker_diarization=True,
            speaker_context_id=speaker_context_id,
        )
        await client.start()
        if client.speaker_context_id:
            active_context = client.speaker_context_id
        started: dict[str, Any] = {"type": "started"}
        if active_context:
            started["speaker_context_id"] = active_context
        await emit(started)

        while True:
            if provider_failed:
                break
            try:
                msg = await receive_websocket_text_frame(client_ws)
            except WebSocketDisconnect:
                break
            if provider_failed:
                break

            if inbound_text_exceeds_limit(msg, max_inbound_text_bytes):
                session_ok = False
                await emit({"type": "error", "code": "too_large", "message": "Message too large"})
                break

            if rate_limiter is not None and not rate_limiter.allow():
                session_ok = False
                await emit({"type": "error", "code": "rate_limit", "message": "Too many messages"})
                break

            try:
                data = json.loads(msg)
            except json.JSONDecodeError:
                continue

            if not isinstance(data, dict):
                continue

            msg_type = data.get("type")
            if msg_type == "start":
                continue

            if msg_type == "append":
                audio_b64 = data.get("audio")
                if not audio_b64 or not isinstance(audio_b64, str):
                    continue
                try:
                    pcm = base64.b64decode(audio_b64, validate=False)
                except (binascii.Error, ValueError):
                    continue
                pcm_bytes += len(pcm)
                if client is not None:
                    await client.send_pcm(pcm)
                continue

            if msg_type == "stop":
                if client is not None:
                    await client.finish()
                    client = None
                await emit_stopped()
                break

    except TencentAsrHandshakeError as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Speaker handshake failed: %s", exc)
        await emit({"type": "error", "code": "upstream", "message": ASR_UPSTREAM_USER_MESSAGE})
    except RuntimeError as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Speaker start failed: %s", exc)
        code = "asr_config" if "not configured" in str(exc).lower() else "upstream"
        message = ASR_CONFIG_USER_MESSAGE if code == "asr_config" else ASR_UPSTREAM_USER_MESSAGE
        await emit({"type": "error", "code": code, "message": message})
    except (OSError, TimeoutError) as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Speaker connect failed: %s", exc)
        await emit({"type": "error", "code": "upstream", "message": ASR_UPSTREAM_USER_MESSAGE})
    except LLM_PIPELINE_ERRORS as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Speaker relay failed: %s", exc)
        await emit({"type": "error", "code": "relay", "message": ASR_RELAY_USER_MESSAGE})
    finally:
        if client is not None:
            try:
                await client.finish()
            except LLM_PIPELINE_ERRORS:
                pass
            client = None
        try:
            await emit_stopped()
        except LLM_PIPELINE_ERRORS:
            pass
        if user is not None:
            try:
                await settle_voice_notes_usage(
                    user=user,
                    pcm_bytes=pcm_bytes,
                    transcript_chars=transcript_chars,
                    started_at=started_at,
                    success=session_ok,
                    model_alias=VOICE_NOTES_SPEAKER_MODEL_ALIAS,
                )
            except LLM_PIPELINE_ERRORS as exc:
                logger.debug("[VoiceNotesASR] speaker settle skipped: %s", exc)
