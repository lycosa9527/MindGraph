"""Member or school channel for image prompts and one-shot speech.

Personal knowledge (embeddings, rerank, file-center OCR and file ASR) stays
on the platform. These helpers cover the other one-shot calls.
"""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
from typing import Any, Optional

import httpx2

from clients.llm.org_custom.factory import build_org_custom_llm_client
from services.features.media_usage import note_knowledge_ocr_call, note_knowledge_vision_call
from services.infrastructure.http.error_handler import LLMProviderError, LLMTimeoutError
from services.llm.error_parsers.org_custom_llm_error_parser import (
    parse_error_json,
    raise_org_custom_llm_http_error,
)
from services.llm.org_custom_client import resolve_effective_custom_llm
from services.llm.org_custom_llm_constants import API_TYPE_OPENAI_CHAT, API_TYPE_OPENAI_RESPONSES
from services.llm.personal_llm_config import load_personal_llm_view, request_user_id
from services.llm.vision_content import openai_vision_messages
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.db.rls_context import get_rls_context
from utils.db.rls_types import MODE_AUTHENTICATED

_OPENAI_AUDIO = frozenset({API_TYPE_OPENAI_CHAT, API_TYPE_OPENAI_RESPONSES})


def _request_organization_id(explicit: Optional[int]) -> Optional[int]:
    if isinstance(explicit, int) and not isinstance(explicit, bool) and explicit > 0:
        return explicit
    ctx = get_rls_context()
    if ctx is None or ctx.mode != MODE_AUTHENTICATED:
        return None
    org_id = ctx.organization_id
    if isinstance(org_id, int) and not isinstance(org_id, bool) and org_id > 0:
        return org_id
    return None


def speech_voice(base_url: str, model: str) -> str:
    """Voice id for OpenAI-compatible /audio/speech on this host."""
    if "siliconflow" in base_url.lower():
        if ":" in model:
            return model
        return f"{model}:alex"
    return "alloy"


async def channel_vision_text(
    *,
    system: str,
    user_text: str,
    image_bytes: bytes,
    mime_type: str,
    max_tokens: int = 4096,
    user_id: Optional[int] = None,
    organization_id: Optional[int] = None,
    media_kind: str = "vision",
) -> Optional[str]:
    """Run an image prompt on the member or school model.

    Returns None when neither channel is on, so the caller keeps the platform
    vision model. A configured channel that fails raises instead of falling back.
    """
    config = await resolve_effective_custom_llm(
        user_id,
        _request_organization_id(organization_id),
    )
    if config is None or not config.is_active:
        return None
    client = build_org_custom_llm_client(config)
    result = await client.chat_completion(
        openai_vision_messages(system, user_text, image_bytes, mime_type),
        temperature=0,
        max_tokens=max_tokens,
    )
    if media_kind == "ocr":
        note_knowledge_ocr_call()
    else:
        note_knowledge_vision_call()
    return str(result.get("content") or "")


async def member_tts_mp3(text: str, user_id: Optional[int] = None) -> Optional[bytes]:
    """Synthesize speech on the member's saved TTS model.

    Returns None when the member has no TTS model, or the wire is not
    OpenAI-compatible audio. HTTP failures raise.
    """
    spoken = text.strip()
    if not spoken:
        return b""
    view = await load_personal_llm_view(request_user_id(user_id))
    if view is None or not view.tts_model:
        return None
    if view.config.api_type not in _OPENAI_AUDIO:
        return None
    url = f"{view.config.base_url.rstrip('/')}/audio/speech"
    body = {
        "model": view.tts_model,
        "input": spoken,
        "voice": speech_voice(view.config.base_url, view.tts_model),
    }
    headers = {"Authorization": f"Bearer {view.config.api_key}", "Content-Type": "application/json"}
    try:
        async with httpx2.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=body)
    except BACKGROUND_INFRA_ERRORS as exc:
        raise LLMTimeoutError(str(exc)) from exc
    if response.status_code >= 400:
        raw = response.text
        raise_org_custom_llm_http_error(
            response.status_code,
            raw,
            provider=view.config.api_type,
            error_data=parse_error_json(raw) or None,
        )
    content_type = response.headers.get("content-type", "")
    if content_type.startswith("audio/") or content_type.startswith("application/octet-stream"):
        if not response.content:
            raise LLMProviderError("Member TTS returned no audio", provider=view.config.api_type)
        return bytes(response.content)
    payload: Any = response.json()
    if isinstance(payload, dict):
        raw_audio = payload.get("audio") or payload.get("data")
        if isinstance(raw_audio, str) and raw_audio:
            return base64.b64decode(raw_audio)
    raise LLMProviderError("Member TTS returned no audio", provider=view.config.api_type)


async def emit_member_tts(text: str, on_audio: Callable[[str, str], Awaitable[None]]) -> bool:
    """Play the member TTS model as one mp3 chunk. False keeps the platform voice."""
    audio = await member_tts_mp3(text)
    if audio is None:
        return False
    if not audio:
        raise LLMProviderError("Member TTS returned no audio", provider=API_TYPE_OPENAI_CHAT)
    await on_audio(base64.b64encode(audio).decode("ascii"), "mp3")
    return True
