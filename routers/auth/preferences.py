"""
User language preferences (UI + prompt output) persisted on the User row.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.messages import Language, Messages
from models.requests.requests_auth import DiagramPreferencesUpdate, LanguagePreferencesUpdate
from services.redis.cache.redis_user_cache import user_cache
from services.utils.error_types import REDIS_ERRORS
from utils.auth import get_current_user
from utils.chinese_language_policy import user_allows_simplified_chinese

from .dependencies import get_language_dependency
from .user_session_prefs import language_preference_patch_fields, user_preference_fields

logger = logging.getLogger(__name__)

router = APIRouter()


@router.patch("/language-preferences")
async def update_language_preferences(
    body: LanguagePreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
):
    """
    Persist interface language, prompt output language, and/or UI version
    for the signed-in user.
    """
    if (
        body.ui_language is None
        and body.prompt_language is None
        and body.ui_version is None
        and body.match_prompt_to_ui is None
        and body.bilingual_ui_enabled is None
        and body.presenter_ui_locale is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide at least one of ui_language, prompt_language, ui_version, "
                "match_prompt_to_ui, bilingual_ui_enabled, presenter_ui_locale"
            ),
        )

    result = await db.execute(select(User).where(User.id == current_user.id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if body.ui_language is not None:
        if body.ui_language.lower() == "zh" and not user_allows_simplified_chinese(user):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=Messages.error("ui_language_zh_not_allowed", lang),
            )
        user.ui_language = body.ui_language
    if body.prompt_language is not None:
        if body.prompt_language.lower() == "zh" and not user_allows_simplified_chinese(user):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=Messages.error("prompt_language_zh_not_allowed", lang),
            )
        user.prompt_language = body.prompt_language
    if body.ui_version is not None:
        user.ui_version = body.ui_version
    if body.match_prompt_to_ui is not None:
        user.match_prompt_to_ui = body.match_prompt_to_ui
    if body.bilingual_ui_enabled is not None:
        user.bilingual_ui_enabled = body.bilingual_ui_enabled
    if body.presenter_ui_locale is not None:
        if body.presenter_ui_locale.lower() == "zh" and not user_allows_simplified_chinese(user):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=Messages.error("ui_language_zh_not_allowed", lang),
            )
        user.presenter_ui_locale = body.presenter_ui_locale

    try:
        await db.commit()
        await db.refresh(user)
    except REDIS_ERRORS as exc:
        logger.error(
            "Failed to save language preferences for user %s: %s",
            user.id,
            exc,
            exc_info=True,
        )
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save preferences",
        ) from exc

    await user_cache.invalidate(user.id, user.phone, getattr(user, "email", None))
    await user_cache.cache_user(user)

    return language_preference_patch_fields(user)


@router.patch("/diagram-preferences")
async def update_diagram_preferences(
    body: DiagramPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Persist 学段, 专业程度, V3 ribbon defaults, and remote open state."""
    stage_set = "education_stage" in body.model_fields_set
    level_set = "ai_content_level" in body.model_fields_set
    ribbon_classic_set = "v3_ribbon_classic" in body.model_fields_set
    ribbon_tab_set = "v3_ribbon_tab" in body.model_fields_set
    remote_set = "classroom_remote_visible" in body.model_fields_set
    quick_access_set = "quick_access_remote_visible" in body.model_fields_set
    prompt_set = "quick_access_prompt_overrides" in body.model_fields_set
    if not any(
        (
            stage_set,
            level_set,
            ribbon_classic_set,
            ribbon_tab_set,
            remote_set,
            quick_access_set,
            prompt_set,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide at least one of education_stage, ai_content_level, "
                "v3_ribbon_classic, v3_ribbon_tab, classroom_remote_visible, "
                "quick_access_remote_visible, quick_access_prompt_overrides"
            ),
        )

    result = await db.execute(select(User).where(User.id == current_user.id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if stage_set:
        user.education_stage = body.education_stage
    if level_set:
        user.ai_content_level = body.ai_content_level
    if ribbon_classic_set:
        user.v3_ribbon_classic = body.v3_ribbon_classic
    if ribbon_tab_set:
        user.v3_ribbon_tab = body.v3_ribbon_tab
    if remote_set:
        user.classroom_remote_visible = body.classroom_remote_visible
    if quick_access_set:
        user.quick_access_remote_visible = body.quick_access_remote_visible
    if prompt_set:
        user.quick_access_prompt_overrides = body.quick_access_prompt_overrides

    try:
        await db.commit()
        await db.refresh(user)
    except REDIS_ERRORS as exc:
        logger.error(
            "Failed to save diagram preferences for user %s: %s",
            user.id,
            exc,
            exc_info=True,
        )
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save preferences",
        ) from exc

    await user_cache.invalidate(user.id, user.phone, getattr(user, "email", None))
    await user_cache.cache_user(user)

    return {
        "education_stage": getattr(user, "education_stage", None),
        "ai_content_level": getattr(user, "ai_content_level", None),
        "v3_ribbon_classic": bool(getattr(user, "v3_ribbon_classic", False)),
        "v3_ribbon_tab": getattr(user, "v3_ribbon_tab", None),
        "classroom_remote_visible": user_preference_fields(user)["classroom_remote_visible"],
        "quick_access_remote_visible": user_preference_fields(user)["quick_access_remote_visible"],
        "quick_access_prompt_overrides": user_preference_fields(user)["quick_access_prompt_overrides"],
    }
