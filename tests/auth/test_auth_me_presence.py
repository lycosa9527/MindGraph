"""GET /api/auth/me must pin signed-in presence without failing the profile."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from routers.auth.session import get_me

_PERSONAL_LLM_OFF = {
    "personal_llm_enabled": False,
    "personal_llm_model": None,
    "personal_llm_provider": None,
    "personal_llm_api_type": None,
}


def _profile_user() -> User:
    """Minimal user object for the /me payload."""
    user = User(id=3, password_hash="x")
    user.phone = "13800000000"
    user.email = None
    user.name = "Tester"
    user.avatar = None
    user.role = "teacher"
    user.organization_id = None
    user.login_password_set = True
    user.last_login = None
    user.ui_language = "zh"
    user.prompt_language = "zh"
    user.ui_version = "chinese"
    user.match_prompt_to_ui = True
    user.allows_simplified_chinese = True
    user.education_stage = None
    user.ai_content_level = None
    return user


@pytest.mark.asyncio
async def test_get_me_touches_signed_in_presence() -> None:
    """Identity heartbeat starts or reuses the national-map session."""
    user = _profile_user()
    request = MagicMock()
    db = MagicMock(spec=AsyncSession)
    touch = AsyncMock()
    tokens = AsyncMock(return_value={"cap": 0, "used_today": 0, "remaining_today": 0})

    with (
        patch("routers.auth.session.touch_signed_in_presence", touch),
        patch(
            "routers.auth.session_user_payload.feature_thinking_coins_enabled",
            return_value=False,
        ),
        patch("routers.auth.session_user_payload.get_user_role", return_value="teacher"),
        patch("routers.auth.session_user_payload.current_user_daily_token_payload", tokens),
        patch("routers.auth.session_user_payload.organization_session_payload", return_value=None),
        patch(
            "routers.auth.session_user_payload.session_custom_llm_fields_for_org_id",
            AsyncMock(return_value={"custom_llm_enabled": False, "custom_llm_model": None}),
        ),
        patch(
            "routers.auth.session_user_payload.session_personal_llm_fields_for_user_id",
            AsyncMock(return_value=_PERSONAL_LLM_OFF),
        ),
    ):
        payload = await get_me(request, user, db)

    touch.assert_awaited_once_with(user=user, request=request)
    assert payload["id"] == 3
    assert payload["phone"] == "13800000000"
    assert payload["role"] == "teacher"
    assert payload["thinking_coins"] == {"balance": 0, "eligible": False}
    tokens.assert_awaited_once_with(3)


@pytest.mark.asyncio
async def test_get_me_returns_profile_if_presence_raises() -> None:
    """A leak from presence must not become a profile 500."""
    user = _profile_user()
    request = MagicMock()
    db = MagicMock(spec=AsyncSession)
    tokens = AsyncMock(return_value={"cap": 0, "used_today": 0, "remaining_today": 0})

    with (
        patch(
            "routers.auth.session.touch_signed_in_presence",
            AsyncMock(side_effect=RuntimeError("tracker down")),
        ),
        patch(
            "routers.auth.session_user_payload.feature_thinking_coins_enabled",
            return_value=False,
        ),
        patch("routers.auth.session_user_payload.get_user_role", return_value="teacher"),
        patch("routers.auth.session_user_payload.current_user_daily_token_payload", tokens),
        patch("routers.auth.session_user_payload.organization_session_payload", return_value=None),
        patch(
            "routers.auth.session_user_payload.session_custom_llm_fields_for_org_id",
            AsyncMock(return_value={"custom_llm_enabled": False, "custom_llm_model": None}),
        ),
        patch(
            "routers.auth.session_user_payload.session_personal_llm_fields_for_user_id",
            AsyncMock(return_value=_PERSONAL_LLM_OFF),
        ),
    ):
        payload = await get_me(request, user, db)

    assert payload["id"] == 3
    assert payload["thinking_coins"] == {"balance": 0, "eligible": False}
    tokens.assert_awaited_once_with(3)
