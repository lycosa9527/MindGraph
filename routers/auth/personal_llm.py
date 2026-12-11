"""Member model channel: OpenAI-compatible URL, key, and model name."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from clients.llm.org_custom.factory import build_org_custom_llm_client
from config.database import get_async_db
from models.domain.auth import User
from models.domain.messages import Language, Messages
from services.infrastructure.http.error_handler import (
    LLMAccessDeniedError,
    LLMContentFilterError,
    LLMInvalidParameterError,
    LLMModelNotFoundError,
    LLMProviderError,
    LLMQuotaExhaustedError,
    LLMRateLimitError,
    LLMServiceError,
    LLMTimeoutError,
)
from services.llm.personal_llm_config import (
    apply_personal_llm,
    clear_personal_llm,
    normalize_personal_provider,
    pause_personal_llm,
    public_personal_llm,
    resolve_personal_api_type,
    view_from_parts,
)
from services.llm.personal_llm_models import list_personal_llm_models
from services.llm.personal_llm_presets import personal_llm_catalog_url
from services.llm.personal_llm_secret import read_personal_llm_api_key
from services.redis.cache.redis_user_cache import user_cache
from utils.auth import get_current_user

from .dependencies import get_language_dependency

logger = logging.getLogger(__name__)

router = APIRouter()


class PersonalLlmBody(BaseModel):
    """Save or probe body. A blank key keeps the stored key on save."""

    provider: str = Field("", max_length=32)
    use_platform: bool = False
    base_url: Optional[str] = Field(None, max_length=512)
    api_key: Optional[str] = Field(None, max_length=4096)
    model: str = Field("", max_length=128)
    api_type: Optional[str] = Field(None, max_length=32)
    asr_model: Optional[str] = Field(None, max_length=128)
    tts_model: Optional[str] = Field(None, max_length=128)


async def _load_user(db: AsyncSession, user_id: int) -> User:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


_FAILURE_KINDS: tuple[tuple[type[LLMServiceError], str], ...] = (
    (LLMAccessDeniedError, "invalid_api_key"),
    (LLMQuotaExhaustedError, "insufficient_quota"),
    (LLMModelNotFoundError, "model_not_found"),
    (LLMRateLimitError, "rate_limit"),
    (LLMInvalidParameterError, "invalid_request"),
    (LLMTimeoutError, "timeout"),
    (LLMContentFilterError, "content_filter"),
    (LLMProviderError, "unavailable"),
)


def _provider_failure(exc: LLMServiceError) -> dict:
    kind = getattr(exc, "failure_kind", None)
    if not isinstance(kind, str) or not kind:
        kind = "unknown"
        for exc_type, mapped in _FAILURE_KINDS:
            if isinstance(exc, exc_type):
                kind = mapped
                break
    message = getattr(exc, "user_message", None) or str(exc)
    return {
        "error": message,
        "error_kind": kind,
        "error_param": getattr(exc, "parameter", None),
    }


async def _commit_user(db: AsyncSession, user: User) -> None:
    await db.commit()
    await db.refresh(user)
    await user_cache.invalidate(user.id, user.phone, getattr(user, "email", None))
    await user_cache.cache_user(user)


@router.get("/personal-llm")
async def get_personal_llm(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict:
    """Return the signed-in member's model channel. The key is masked."""
    user = await _load_user(db, int(current_user.id))
    return public_personal_llm(user)


@router.put("/personal-llm")
async def put_personal_llm(
    body: PersonalLlmBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> dict:
    """Save the member channel, or keep it stored while MindGraph's models are used."""
    user = await _load_user(db, int(current_user.id))
    if body.use_platform:
        pause_personal_llm(user)
        await _commit_user(db, user)
        logger.info("[PersonalLlm] paused user=%s", user.id)
        return public_personal_llm(user)
    error_key = apply_personal_llm(
        user,
        provider=body.provider,
        base_url=body.base_url,
        api_key=body.api_key,
        model=body.model,
        api_type=body.api_type,
        asr_model=body.asr_model,
        tts_model=body.tts_model,
    )
    if error_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error(error_key, lang),
        )
    await _commit_user(db, user)
    logger.info("[PersonalLlm] saved user=%s provider=%s model=%s", user.id, body.provider, body.model)
    return public_personal_llm(user)


@router.delete("/personal-llm")
async def delete_personal_llm(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict:
    """Clear the member channel."""
    user = await _load_user(db, int(current_user.id))
    clear_personal_llm(user)
    await _commit_user(db, user)
    return public_personal_llm(user)


@router.post("/personal-llm/probe")
async def probe_personal_llm(
    body: PersonalLlmBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> dict:
    """Ping the draft or stored key with one short chat completion."""
    user = await _load_user(db, int(current_user.id))
    stored_key = read_personal_llm_api_key(getattr(user, "personal_llm_api_key", None))
    draft_key = (body.api_key or "").strip() or stored_key
    view = view_from_parts(body.provider, body.base_url, draft_key, body.model, body.api_type)
    if view is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error("custom_llm_incomplete", lang),
        )
    try:
        client = build_org_custom_llm_client(view.config)
        await client.probe()
    except LLMServiceError as exc:
        return {"online": False, **_provider_failure(exc)}
    return {"online": True, "error": None, "error_kind": None, "error_param": None}


@router.post("/personal-llm/models")
async def list_personal_llm_model_ids(
    body: PersonalLlmBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> dict:
    """Ask the member's endpoint for model ids they can pick."""
    user = await _load_user(db, int(current_user.id))
    provider_id = normalize_personal_provider(body.provider)
    wire = resolve_personal_api_type(provider_id, body.api_type) if provider_id else ""
    if not provider_id or not wire:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error("custom_llm_invalid_type", lang),
        )
    stored_key = read_personal_llm_api_key(getattr(user, "personal_llm_api_key", None))
    draft_key = (body.api_key or "").strip() or stored_key
    try:
        catalog = personal_llm_catalog_url(provider_id, body.base_url or "", wire)
        models = await list_personal_llm_models(wire, catalog, str(draft_key))
    except LLMServiceError as exc:
        return {"models": [], **_provider_failure(exc)}
    return {"models": models, "error": None, "error_kind": None, "error_param": None}
