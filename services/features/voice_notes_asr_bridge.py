"""Browser voice-notes WebSocket relay to DashScope Fun-ASR realtime.

Protocol (browser → server):
  {"type": "start", "diarization_enabled": true}
  {"type": "append", "audio": "<base64 pcm16>"}
  {"type": "stop"}

Protocol (server → browser):
  {"type": "started"}
  {"type": "snapshot", "sentences": [{"text": "...", "speaker_id": 0, "final": true}]}
  {"type": "stopped"}
  {"type": "error", "code": "...", "message": "..."}

When ``diarization_enabled`` is true, the session is handed to the Tencent
speaker engine (``16k_zh_en_speaker_2.0``), which returns ``speaker_id``.
Fun-ASR realtime stays the path when diarization is off; it has no speaker ids.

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
from websockets.exceptions import InvalidHandshake

from models.domain.auth import User
from services.features.tencent_asr_v2_sentences import (
    TencentAsrSentence,
    TencentAsrTranscriptStore,
    snapshot_browser_payload,
)
from services.features.voice_notes_speaker_relay import run_voice_notes_speaker_relay
from services.features.voice_notes_usage import settle_voice_notes_usage
from services.kitty.asr.audio_format import is_silent_asr_provider_error
from services.kitty.asr.fun_asr_realtime import FunAsrRealtimeClient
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


def voice_notes_error_json(code: str, message: str) -> str:
    """JSON error frame for the voice-notes browser client."""
    return json.dumps({"type": "error", "code": code, "message": message})


def voice_notes_diarization_enabled(start_msg: dict[str, Any]) -> bool:
    """Parse 区分说话人 from the bootstrap frame."""
    raw = start_msg.get("diarization_enabled")
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    if isinstance(raw, str):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    return False


def voice_notes_dashscope_config_error(exc: BaseException) -> bool:
    """True when Fun-ASR failed because the DashScope key or workspace is missing."""
    text = str(exc)
    if "task-started timeout" in text:
        return False
    lowered = text.lower()
    return "not configured" in lowered or "api key" in lowered or "workspace" in lowered


def _transcript_chars_from_sentences(sentences: list[TencentAsrSentence]) -> int:
    """Count committed (steady) sentence characters for usage settle."""
    return sum(len(item.text) for item in sentences if item.is_final)


class _VoiceNotesFunAsrTail:
    """Fold Fun-ASR partials into the snapshot store (one live sentence at a time)."""

    def __init__(self) -> None:
        self.store = TencentAsrTranscriptStore()
        self._next_id = 0

    def apply(self, text: str, sentence_end: bool) -> list[TencentAsrSentence]:
        """Replace the live line, or commit it when Fun-ASR marks sentence_end."""
        cleaned = text.strip()
        if not cleaned:
            return self.store.snapshot()
        sentence = TencentAsrSentence(
            text=cleaned,
            sentence_id=self._next_id,
            speaker_id=0,
            is_final=sentence_end,
            start_time=0,
            end_time=0,
        )
        rows = self.store.apply([sentence])
        if sentence_end:
            self._next_id += 1
        return rows


async def run_voice_notes_asr_relay(
    client_ws: WebSocket,
    *,
    user: Optional[User] = None,
    diarization_enabled: bool = False,
    speaker_context_id: str = "",
    rate_limiter: Optional[WebsocketMessageRateLimiter] = None,
    max_inbound_text_bytes: int = DEFAULT_MAX_WS_TEXT_BYTES,
) -> None:
    """Relay authenticated browser PCM to Fun-ASR, or the speaker engine."""
    if diarization_enabled:
        await run_voice_notes_speaker_relay(
            client_ws,
            user=user,
            speaker_context_id=speaker_context_id,
            rate_limiter=rate_limiter,
            max_inbound_text_bytes=max_inbound_text_bytes,
        )
        return

    client: Optional[FunAsrRealtimeClient] = None
    stopped_emitted = False
    pcm_bytes = 0
    transcript_chars = 0
    started_at = time.monotonic()
    session_ok = True
    provider_failed = False
    tail = _VoiceNotesFunAsrTail()

    async def emit(payload: dict[str, Any]) -> None:
        await safe_websocket_send_text(client_ws, json.dumps(payload))

    async def on_partial(text: str, sentence_end: bool) -> None:
        nonlocal transcript_chars
        rows = tail.apply(text, sentence_end)
        transcript_chars = _transcript_chars_from_sentences(rows)
        await emit(snapshot_browser_payload(rows))

    async def on_provider_error(message: str) -> None:
        nonlocal session_ok, provider_failed
        if is_silent_asr_provider_error(message):
            logger.debug("[VoiceNotesASR] silent audio ignored: %s", message)
            return
        session_ok = False
        provider_failed = True
        logger.warning("[VoiceNotesASR] Provider error: %s", message)
        await emit({"type": "error", "code": "upstream", "message": ASR_RELAY_USER_MESSAGE})

    async def emit_stopped() -> None:
        nonlocal stopped_emitted
        if stopped_emitted:
            return
        stopped_emitted = True
        await emit({"type": "stopped"})

    logger.debug(
        "[VoiceNotesASR] DashScope Fun-ASR relay diarization=%s speaker_context=%s",
        diarization_enabled,
        bool(speaker_context_id),
    )

    try:
        client = FunAsrRealtimeClient(
            on_partial=on_partial,
            on_error=on_provider_error,
        )
        await client.start()
        await emit({"type": "started"})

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
                if provider_failed:
                    break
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
                if provider_failed:
                    break
                continue

            if msg_type == "stop":
                if client is not None:
                    await client.finish()
                    client = None
                await emit_stopped()
                break

    except RuntimeError as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Start failed: %s", exc)
        if voice_notes_dashscope_config_error(exc):
            await emit({"type": "error", "code": "asr_config", "message": ASR_CONFIG_USER_MESSAGE})
        else:
            await emit({"type": "error", "code": "upstream", "message": ASR_UPSTREAM_USER_MESSAGE})
    except (InvalidHandshake, OSError, TimeoutError) as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Upstream connect failed: %s", exc)
        await emit({"type": "error", "code": "upstream", "message": ASR_UPSTREAM_USER_MESSAGE})
    except LLM_PIPELINE_ERRORS as exc:
        session_ok = False
        logger.warning("[VoiceNotesASR] Relay failed: %s", exc)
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
                )
            except LLM_PIPELINE_ERRORS as exc:
                logger.debug("[VoiceNotesASR] settle skipped: %s", exc)
