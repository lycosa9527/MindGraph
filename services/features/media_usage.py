"""Proxy token recording for billed media calls that have no LLM usage payload.

Audio sessions use the same 100 tokens-per-second proxy as voice notes.
Image, OCR, embed, and TTS calls use a fixed proxy so they appear in
``token_usage`` and the daily cap.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from typing import Any, Optional

from models.domain.messages import Language
from services.auth.thinking_coin.token_usage_link import (
    TokenUsageSnapshot,
    insert_token_usage_row,
    merge_usage_dicts,
)
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success,
    thinking_coins_apply_to_user,
)
from services.llm.manual_usage import record_manual_usage, usage_token_fields
from services.redis.cache.redis_user_cache import user_cache
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

TOKENS_PER_AUDIO_SECOND = 100
PCM16K_BYTES_PER_SECOND = 16_000 * 2
IMAGE_PROXY_TOKENS = 800
OCR_PROXY_TOKENS = 400
VISION_PROXY_TOKENS = 600
EMBED_PROXY_TOKENS = 50
TTS_TOKENS_PER_CHAR = 4
MEDIA_PREFLIGHT_TOKENS = 1

_KNOWLEDGE_MEDIA: ContextVar[Optional[dict[str, int]]] = ContextVar(
    "knowledge_media_usage",
    default=None,
)


def audio_proxy_tokens(seconds: float, transcript_chars: int = 0) -> dict[str, int]:
    """Map audio duration to the voice-notes token proxy."""
    input_tokens = int(round(max(0.0, seconds) * TOKENS_PER_AUDIO_SECOND))
    output_tokens = max(0, int(transcript_chars))
    return {
        "prompt_tokens": input_tokens,
        "completion_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def proxy_usage(total_tokens: int, output_tokens: int = 0) -> dict[str, int]:
    """Build a usage dict from a proxy total."""
    total = max(0, int(total_tokens))
    output = max(0, int(output_tokens))
    prompt = max(0, total - output)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": output,
        "total_tokens": prompt + output,
    }


def tts_proxy_tokens(chars: int) -> dict[str, int]:
    """Map spoken characters to a TTS token proxy."""
    total = max(50, int(chars) * TTS_TOKENS_PER_CHAR) if chars > 0 else 0
    return proxy_usage(total)


def image_batch_usage(
    usage_data: Optional[dict[str, Any]],
    image_count: int = 1,
) -> dict[str, int]:
    """Keep provider token fields, or fall back to a per-image proxy."""
    _input_tokens, _output_tokens, total_tokens = usage_token_fields(usage_data)
    if total_tokens > 0:
        data = usage_data or {}
        return {
            "prompt_tokens": int(data.get("prompt_tokens") or data.get("input_tokens") or 0),
            "completion_tokens": int(data.get("completion_tokens") or data.get("output_tokens") or 0),
            "total_tokens": total_tokens,
        }
    count = max(1, int(image_count or 1))
    if isinstance(usage_data, dict) and usage_data.get("image_count") is not None:
        try:
            count = max(1, int(usage_data["image_count"]))
        except (TypeError, ValueError):
            count = max(1, int(image_count or 1))
    return proxy_usage(count * IMAGE_PROXY_TOKENS)


def merge_enhance_and_image_usage(
    enhance_usage: Optional[dict[str, Any]],
    image_usage: Optional[dict[str, Any]] = None,
) -> dict[str, int]:
    """Add the image-generation proxy onto optional prompt-enhance tokens."""
    return merge_usage_dicts(
        [
            enhance_usage or {},
            image_batch_usage(image_usage, 1),
        ]
    )


def _coerce_user_id(user_id: Any) -> Optional[int]:
    """Return a positive int user id, or None."""
    if user_id is None or isinstance(user_id, bool):
        return None
    try:
        value = int(user_id)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


async def _organization_id_for_user(
    user_id: int,
    organization_id: Optional[int],
) -> Optional[int]:
    """Prefer the caller org id; otherwise read the user cache."""
    if organization_id is not None:
        return int(organization_id)
    try:
        user = await user_cache.get_by_id(int(user_id))
    except BACKGROUND_INFRA_ERRORS:
        return None
    org_id = getattr(user, "organization_id", None) if user is not None else None
    return int(org_id) if org_id is not None else None


async def assert_media_usage_budget(
    user: Any,
    request_type: str,
    *,
    lang: Language = "zh",
) -> None:
    """Preflight thinking-coin balance or daily token cap before a media call."""
    user_id = _coerce_user_id(getattr(user, "id", None))
    if user_id is None:
        return
    organization_id = getattr(user, "organization_id", None)
    org_id = int(organization_id) if organization_id is not None else None
    await assert_user_media_budget(user_id, org_id, request_type, lang=lang)


async def assert_user_media_budget(
    user_id: Optional[int],
    organization_id: Optional[int],
    request_type: str,
    *,
    lang: Language = "zh",
) -> None:
    """Preflight media spend when only numeric user and org ids are known."""
    uid = _coerce_user_id(user_id)
    if uid is None:
        return
    org_id = int(organization_id) if organization_id is not None else None
    await assert_llm_usage_budget(
        uid,
        org_id,
        request_type,
        estimated_tokens=MEDIA_PREFLIGHT_TOKENS,
        lang=lang,
    )


async def assert_session_media_budget(session: dict[str, Any], request_type: str) -> None:
    """Preflight Kitty ASR / TTS from a voice-session dict."""
    await assert_user_media_budget(
        session.get("user_id"),
        session.get("organization_id"),
        request_type,
    )


async def settle_media_usage(
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
    request_type: str,
    model_alias: str,
    usage_data: dict[str, Any],
    endpoint_path: str,
    response_time: float,
    bill_coins: bool = False,
    conversation_id: Optional[str] = None,
    api_key_id: Optional[int] = None,
) -> None:
    """Record media proxy tokens and optionally debit thinking coins."""
    uid = _coerce_user_id(user_id)
    if uid is None:
        return
    org_id = await _organization_id_for_user(uid, organization_id)
    try:
        snapshot = await record_manual_usage(
            model_alias=model_alias,
            usage_data=usage_data,
            request_type=request_type,
            user_id=uid,
            organization_id=org_id,
            endpoint_path=endpoint_path,
            conversation_id=conversation_id,
            api_key_id=api_key_id,
            response_time=response_time,
            success=True,
        )
        if snapshot is not None:
            await _persist_coin_snapshot(
                user_id=uid,
                organization_id=org_id,
                request_type=request_type,
                snapshot=snapshot,
                bill_coins=bill_coins,
            )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[MediaUsage] record failed request_type=%s: %s", request_type, exc)


async def settle_generated_image_usage(
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
    request_type: str,
    model_alias: str,
    usage_data: Optional[dict[str, Any]],
    image_count: int,
    endpoint_path: str,
    response_time: float,
    conversation_id: Optional[str] = None,
) -> None:
    """Record one image-generation batch, using a per-image proxy when needed."""
    await settle_media_usage(
        user_id=user_id,
        organization_id=organization_id,
        request_type=request_type,
        model_alias=model_alias,
        usage_data=image_batch_usage(usage_data, image_count),
        endpoint_path=endpoint_path,
        response_time=response_time,
        conversation_id=conversation_id,
        bill_coins=True,
    )


async def _persist_coin_snapshot(
    *,
    user_id: int,
    organization_id: Optional[int],
    request_type: str,
    snapshot: TokenUsageSnapshot,
    bill_coins: bool,
) -> None:
    """Insert the coin-user token row; debit only when ``bill_coins`` is set."""
    if not await thinking_coins_apply_to_user(user_id, organization_id):
        return
    if bill_coins:
        await thinking_coin_post_llm_success(
            user_id,
            organization_id,
            request_type,
            snapshot,
        )
        return
    async with user_rls_session(user_id, organization_id) as db:
        await insert_token_usage_row(db, snapshot)
        await db.commit()


async def settle_audio_session_usage(
    *,
    user: Any,
    request_type: str,
    model_alias: str,
    started_at: float,
    endpoint_path: str,
    transcript_chars: int = 0,
    bill_coins: bool = True,
) -> None:
    """Record one audio relay session from elapsed wall time."""
    elapsed = max(0.0, time.monotonic() - started_at)
    usage = audio_proxy_tokens(elapsed, transcript_chars)
    if usage["total_tokens"] <= 0:
        return
    await settle_media_usage(
        user_id=getattr(user, "id", None),
        organization_id=getattr(user, "organization_id", None),
        request_type=request_type,
        model_alias=model_alias,
        usage_data=usage,
        endpoint_path=endpoint_path,
        response_time=elapsed,
        bill_coins=bill_coins,
    )


async def settle_kitty_asr_usage(session: dict[str, Any], nbytes: int, text: str) -> None:
    """Record one Kitty Fun-ASR utterance from PCM bytes."""
    seconds = max(0, int(nbytes)) / float(PCM16K_BYTES_PER_SECOND)
    usage = audio_proxy_tokens(seconds, len(text or ""))
    if usage["total_tokens"] <= 0:
        return
    await settle_media_usage(
        user_id=session.get("user_id"),
        organization_id=session.get("organization_id"),
        request_type="kitty_asr",
        model_alias="fun-asr-realtime",
        usage_data=usage,
        endpoint_path="/api/ws/kitty",
        response_time=seconds,
        bill_coins=True,
    )


async def settle_kitty_tts_usage(session: dict[str, Any], text: str) -> None:
    """Record one Kitty TTS utterance from spoken character count."""
    usage = tts_proxy_tokens(len(text or ""))
    if usage["total_tokens"] <= 0:
        return
    await settle_media_usage(
        user_id=session.get("user_id"),
        organization_id=session.get("organization_id"),
        request_type="kitty_tts",
        model_alias="cosyvoice",
        usage_data=usage,
        endpoint_path="/api/ws/kitty",
        response_time=0.0,
        bill_coins=True,
    )


def begin_knowledge_media_scope() -> Token:
    """Start counting DashScope OCR / ASR / embed calls on this task."""
    return _KNOWLEDGE_MEDIA.set({"ocr_calls": 0, "asr_chars": 0, "embed_calls": 0, "vision_calls": 0})


def reset_knowledge_media_scope(token: Token) -> None:
    """Restore the previous knowledge media counter."""
    _KNOWLEDGE_MEDIA.reset(token)


def knowledge_media_snapshot() -> dict[str, int]:
    """Copy the current knowledge media counters."""
    bucket = _KNOWLEDGE_MEDIA.get()
    if bucket is None:
        return {"ocr_calls": 0, "asr_chars": 0, "embed_calls": 0, "vision_calls": 0}
    return dict(bucket)


def _bump_knowledge_media(key: str, amount: int = 1) -> None:
    """Increment a knowledge media counter when a scope is active."""
    bucket = _KNOWLEDGE_MEDIA.get()
    if bucket is None:
        return
    bucket[key] = int(bucket.get(key) or 0) + max(0, int(amount))


def note_knowledge_ocr_call() -> None:
    """Count one successful DashScope OCR call."""
    _bump_knowledge_media("ocr_calls")


def note_knowledge_asr_chars(chars: int) -> None:
    """Count transcribed characters from file ASR."""
    _bump_knowledge_media("asr_chars", chars)


def note_knowledge_embed_call() -> None:
    """Count one successful query embedding."""
    _bump_knowledge_media("embed_calls")


def note_knowledge_vision_call() -> None:
    """Count one successful vision rebuild call."""
    _bump_knowledge_media("vision_calls")


async def settle_knowledge_media_scope(
    *,
    user_id: int,
    organization_id: Optional[int],
    snapshot: dict[str, int],
    endpoint_path: str,
    ocr_request_type: str = "knowledge_ocr",
) -> None:
    """Write token rows for OCR / ASR / embed / vision counted in this scope."""
    ocr_calls = int(snapshot.get("ocr_calls") or 0)
    asr_chars = int(snapshot.get("asr_chars") or 0)
    embed_calls = int(snapshot.get("embed_calls") or 0)
    vision_calls = int(snapshot.get("vision_calls") or 0)
    if ocr_calls:
        await settle_media_usage(
            user_id=user_id,
            organization_id=organization_id,
            request_type=ocr_request_type,
            model_alias="qwen-vl",
            usage_data=proxy_usage(ocr_calls * OCR_PROXY_TOKENS),
            endpoint_path=endpoint_path,
            response_time=0.0,
            bill_coins=True,
        )
    if asr_chars:
        await settle_media_usage(
            user_id=user_id,
            organization_id=organization_id,
            request_type="knowledge_file_asr",
            model_alias="fun-asr-file",
            usage_data=audio_proxy_tokens(max(1.0, asr_chars / 15.0), asr_chars),
            endpoint_path=endpoint_path,
            response_time=0.0,
            bill_coins=True,
        )
    if embed_calls:
        await settle_media_usage(
            user_id=user_id,
            organization_id=organization_id,
            request_type="knowledge_embed",
            model_alias="qwen3-vl-embedding",
            usage_data=proxy_usage(embed_calls * EMBED_PROXY_TOKENS),
            endpoint_path=endpoint_path,
            response_time=0.0,
            bill_coins=True,
        )
    if vision_calls:
        await settle_media_usage(
            user_id=user_id,
            organization_id=organization_id,
            request_type="canvas_vision",
            model_alias="qwen-vl",
            usage_data=proxy_usage(vision_calls * VISION_PROXY_TOKENS),
            endpoint_path=endpoint_path,
            response_time=0.0,
            bill_coins=True,
        )


def schedule_query_embed_usage(user_id: int) -> None:
    """Record one query embedding when a loop is running."""
    if _KNOWLEDGE_MEDIA.get() is not None:
        note_knowledge_embed_call()
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(
        settle_media_usage(
            user_id=user_id,
            organization_id=None,
            request_type="knowledge_embed",
            model_alias="qwen3-vl-embedding",
            usage_data=proxy_usage(EMBED_PROXY_TOKENS),
            endpoint_path="/internal/knowledge-embed",
            response_time=0.0,
            bill_coins=True,
        )
    )


@asynccontextmanager
async def track_knowledge_media_usage(
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
    endpoint_path: str,
    ocr_request_type: str = "knowledge_ocr",
) -> AsyncIterator[None]:
    """Count DashScope media calls in this block and settle them afterwards."""
    token = begin_knowledge_media_scope()
    try:
        yield
    finally:
        snapshot = knowledge_media_snapshot()
        reset_knowledge_media_scope(token)
        uid = _coerce_user_id(user_id)
        if uid is not None:
            await settle_knowledge_media_scope(
                user_id=uid,
                organization_id=organization_id,
                snapshot=snapshot,
                endpoint_path=endpoint_path,
                ocr_request_type=ocr_request_type,
            )
