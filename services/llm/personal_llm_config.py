"""Load and save a member's OpenAI-compatible model channel."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select

from models.domain.auth import User
from services.llm.org_custom_llm_constants import (
    API_TYPE_ANTHROPIC,
    API_TYPE_GEMINI,
    API_TYPE_OPENAI_CHAT,
    API_TYPE_OPENAI_RESPONSES,
    CUSTOM_LLM_MODEL_MAX_LENGTH,
    CUSTOM_LLM_URL_MAX_LENGTH,
    OrgCustomLlmConfig,
)
from services.llm.org_custom_llm_urls import GEMINI_DEFAULT_ROOT, validated_api_root
from services.llm.personal_llm_presets import (
    PERSONAL_LLM_CHAT_ONLY,
    PERSONAL_LLM_PROVIDERS,
    align_personal_llm_url,
)
from services.llm.personal_llm_secret import (
    PERSONAL_LLM_KEY_PLACEHOLDER,
    read_personal_llm_api_key,
    seal_personal_llm_api_key,
)
from utils.db.rls_context import get_rls_context
from utils.db.rls_types import MODE_AUTHENTICATED
from utils.db.session_open import system_rls_session

_CHINA_API_TYPES = frozenset({API_TYPE_OPENAI_CHAT, API_TYPE_OPENAI_RESPONSES})
_CHAT_ONLY_API_TYPES = frozenset({API_TYPE_OPENAI_CHAT})
_THIRD_API_TYPES = frozenset(
    {
        API_TYPE_OPENAI_CHAT,
        API_TYPE_OPENAI_RESPONSES,
        API_TYPE_ANTHROPIC,
        API_TYPE_GEMINI,
    }
)
_CACHE_TTL_SECONDS = 5.0
_CONFIG_CACHE: dict[int, tuple[float, Optional["PersonalLlmView"]]] = {}


@dataclass(frozen=True)
class PersonalLlmView:
    """Active personal channel. The wire format is the stored API type."""

    provider: str
    config: OrgCustomLlmConfig
    asr_model: str = ""
    tts_model: str = ""


def positive_user_id(value: Any) -> Optional[int]:
    """Return a positive user id, ignoring bools."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value <= 0:
        return None
    return value


def request_user_id(explicit: Any) -> Optional[int]:
    """Prefer the call argument, then the authenticated request context."""
    found = positive_user_id(explicit)
    if found is not None:
        return found
    ctx = get_rls_context()
    if ctx is None or ctx.mode != MODE_AUTHENTICATED:
        return None
    return positive_user_id(ctx.user_id)


def _strip(value: Any, max_length: int) -> str:
    text = str(value).strip() if value is not None else ""
    if len(text) > max_length:
        return text[:max_length]
    return text


def normalize_personal_provider(raw: Any) -> str:
    """Return a known provider id, or empty when the value is not a preset."""
    value = str(raw).strip() if raw is not None else ""
    if value == "openai":
        return "custom"
    if value in PERSONAL_LLM_PROVIDERS:
        return value
    return ""


def resolve_personal_api_type(provider_id: str, raw: Any) -> str:
    """Chat Completions is the default. An unknown explicit type is rejected."""
    if provider_id == "custom":
        allowed = _THIRD_API_TYPES
    elif provider_id in PERSONAL_LLM_CHAT_ONLY:
        allowed = _CHAT_ONLY_API_TYPES
    else:
        allowed = _CHINA_API_TYPES
    value = str(raw).strip() if raw is not None else ""
    if not value:
        return API_TYPE_OPENAI_CHAT
    if value in allowed:
        return value
    return ""


def view_from_parts(
    provider: Any,
    base_url: Any,
    api_key: Any,
    model: Any,
    api_type: Any = None,
) -> Optional[PersonalLlmView]:
    """Build an active view, or None when the channel is incomplete."""
    provider_id = normalize_personal_provider(provider)
    if not provider_id:
        return None
    wire = resolve_personal_api_type(provider_id, api_type)
    if not wire:
        return None
    root = align_personal_llm_url(
        provider_id,
        _strip(base_url, CUSTOM_LLM_URL_MAX_LENGTH),
        wire,
    )
    if not root and wire == API_TYPE_GEMINI:
        root = GEMINI_DEFAULT_ROOT
    config = OrgCustomLlmConfig(
        api_type=wire,
        base_url=validated_api_root(root),
        api_key=_strip(api_key, 4096),
        model=_strip(model, CUSTOM_LLM_MODEL_MAX_LENGTH),
    )
    if not config.is_active:
        return None
    return PersonalLlmView(provider=provider_id, config=config)


def _channel_paused(user: Optional[User]) -> bool:
    """True when the member asked to use MindGraph's own models."""
    if user is None:
        return False
    return bool(getattr(user, "personal_llm_paused", False))


def stored_view_from_user(user: Optional[User]) -> Optional[PersonalLlmView]:
    """Saved channel, including one the member has switched off."""
    if user is None:
        return None
    view = view_from_parts(
        getattr(user, "personal_llm_provider", None),
        getattr(user, "personal_llm_base_url", None),
        read_personal_llm_api_key(getattr(user, "personal_llm_api_key", None)),
        getattr(user, "personal_llm_model", None),
        getattr(user, "personal_llm_api_type", None),
    )
    if view is None:
        return None
    return PersonalLlmView(
        provider=view.provider,
        config=view.config,
        asr_model=_strip(getattr(user, "personal_llm_asr_model", None), CUSTOM_LLM_MODEL_MAX_LENGTH),
        tts_model=_strip(getattr(user, "personal_llm_tts_model", None), CUSTOM_LLM_MODEL_MAX_LENGTH),
    )


def view_from_user(user: Optional[User]) -> Optional[PersonalLlmView]:
    """Active channel. A paused row keeps its key but is not used for calls."""
    if _channel_paused(user):
        return None
    return stored_view_from_user(user)


def session_fields_from_view(view: Optional[PersonalLlmView]) -> dict[str, Any]:
    """Public session fields. The key and URL stay off the session payload."""
    if view is None:
        return {
            "personal_llm_enabled": False,
            "personal_llm_model": None,
            "personal_llm_provider": None,
            "personal_llm_api_type": None,
        }
    return {
        "personal_llm_enabled": True,
        "personal_llm_model": view.config.model,
        "personal_llm_provider": view.provider,
        "personal_llm_api_type": view.config.api_type,
    }


def public_personal_llm(user: Optional[User]) -> dict[str, Any]:
    """Settings payload. The key is masked. A paused channel still returns its fields."""
    view = stored_view_from_user(user)
    if user is None or view is None:
        return {
            "enabled": False,
            "provider": None,
            "base_url": None,
            "model": None,
            "api_type": None,
            "asr_model": None,
            "tts_model": None,
            "api_key_masked": None,
        }
    key = read_personal_llm_api_key(getattr(user, "personal_llm_api_key", None))
    asr_name = _strip(getattr(user, "personal_llm_asr_model", None), CUSTOM_LLM_MODEL_MAX_LENGTH)
    tts_name = _strip(getattr(user, "personal_llm_tts_model", None), CUSTOM_LLM_MODEL_MAX_LENGTH)
    return {
        "enabled": not _channel_paused(user),
        "provider": view.provider,
        "base_url": view.config.base_url,
        "model": view.config.model,
        "api_type": view.config.api_type,
        "asr_model": asr_name or None,
        "tts_model": tts_name or None,
        "api_key_masked": PERSONAL_LLM_KEY_PLACEHOLDER if key else None,
    }


def invalidate_personal_llm_cache(user_id: int) -> None:
    """Drop the short-lived config cache after the member saves or clears."""
    _CONFIG_CACHE.pop(int(user_id), None)


def clear_personal_llm(user: User) -> None:
    """Remove the member channel so later calls use the school or platform."""
    setattr(user, "personal_llm_provider", None)
    setattr(user, "personal_llm_base_url", None)
    setattr(user, "personal_llm_api_key", None)
    setattr(user, "personal_llm_model", None)
    setattr(user, "personal_llm_api_type", None)
    setattr(user, "personal_llm_asr_model", None)
    setattr(user, "personal_llm_tts_model", None)
    setattr(user, "personal_llm_paused", False)
    user_id = positive_user_id(getattr(user, "id", None))
    if user_id is not None:
        invalidate_personal_llm_cache(user_id)


def pause_personal_llm(user: User) -> None:
    """Use MindGraph's own models. The saved URL, key, and model names stay."""
    setattr(user, "personal_llm_paused", True)
    user_id = positive_user_id(getattr(user, "id", None))
    if user_id is not None:
        invalidate_personal_llm_cache(user_id)


def apply_personal_llm(
    user: User,
    *,
    provider: Any,
    base_url: Any,
    api_key: Any,
    model: Any,
    api_type: Any = None,
    asr_model: Any = None,
    tts_model: Any = None,
) -> Optional[str]:
    """Write a complete channel. Return a message key when the draft is invalid."""
    provider_id = normalize_personal_provider(provider)
    if not provider_id:
        return "custom_llm_invalid_type"
    if api_type and not resolve_personal_api_type(provider_id, api_type):
        return "custom_llm_invalid_type"
    stored_key = read_personal_llm_api_key(getattr(user, "personal_llm_api_key", None))
    incoming_key = _strip(api_key, 4096)
    key = incoming_key or stored_key
    draft_url = _strip(base_url, CUSTOM_LLM_URL_MAX_LENGTH)
    view = view_from_parts(provider_id, draft_url, key, model, api_type)
    if view is None:
        return "custom_llm_incomplete"
    setattr(user, "personal_llm_provider", view.provider)
    setattr(user, "personal_llm_base_url", view.config.base_url)
    setattr(user, "personal_llm_api_key", seal_personal_llm_api_key(view.config.api_key))
    setattr(user, "personal_llm_model", view.config.model)
    setattr(user, "personal_llm_api_type", view.config.api_type)
    setattr(user, "personal_llm_asr_model", _strip(asr_model, CUSTOM_LLM_MODEL_MAX_LENGTH) or None)
    setattr(user, "personal_llm_tts_model", _strip(tts_model, CUSTOM_LLM_MODEL_MAX_LENGTH) or None)
    setattr(user, "personal_llm_paused", False)
    user_id = positive_user_id(getattr(user, "id", None))
    if user_id is not None:
        invalidate_personal_llm_cache(user_id)
    return None


async def load_personal_llm_config(user_id: Optional[int]) -> Optional[OrgCustomLlmConfig]:
    """Active personal channel, or None. Callers then fall through to the school."""
    view = await load_personal_llm_view(user_id)
    if view is None:
        return None
    return view.config


async def load_personal_llm_view(user_id: Optional[int]) -> Optional[PersonalLlmView]:
    """Load the member channel from the database, with a short process cache."""
    found = positive_user_id(user_id)
    if found is None:
        return None
    now = time.monotonic()
    cached = _CONFIG_CACHE.get(found)
    if cached is not None and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    async with system_rls_session() as db:
        user = (await db.execute(select(User).where(User.id == found))).scalar_one_or_none()
        view = view_from_user(user)
    _CONFIG_CACHE[found] = (now, view)
    return view


async def session_personal_llm_fields_for_user_id(user_id: Optional[int]) -> dict[str, Any]:
    """Session flags from the same loader used for routing."""
    return session_fields_from_view(await load_personal_llm_view(user_id))
