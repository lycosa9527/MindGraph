"""Shared user preference fields for login / register /me JSON payloads."""

from typing import Any

from models.domain.auth import User
from services.utils.quick_access_prompts import clean_quick_access_prompt_overrides
from utils.chinese_language_policy import user_allows_simplified_chinese
from utils.ui_languages import UI_LANGUAGE_CODES


def _bool_pref(user: User, name: str, default: bool) -> bool:
    """Read a boolean user column, applying the column default when unset."""
    value = getattr(user, name, default)
    if value is None:
        return default
    return bool(value)


def user_preference_fields(user: User) -> dict[str, Any]:
    """Return persisted personalization fields for an authenticated session user."""
    return {
        "ui_language": getattr(user, "ui_language", None),
        "prompt_language": getattr(user, "prompt_language", None),
        "ui_version": getattr(user, "ui_version", None),
        "match_prompt_to_ui": _bool_pref(user, "match_prompt_to_ui", True),
        "bilingual_ui_enabled": _bool_pref(user, "bilingual_ui_enabled", False),
        "presenter_ui_locale": getattr(user, "presenter_ui_locale", None),
        "allows_simplified_chinese": user_allows_simplified_chinese(user),
        "education_stage": getattr(user, "education_stage", None),
        "ai_content_level": getattr(user, "ai_content_level", None),
        "v3_ribbon_classic": bool(getattr(user, "v3_ribbon_classic", False)),
        "v3_ribbon_tab": getattr(user, "v3_ribbon_tab", None),
        "classroom_remote_visible": _bool_pref(user, "classroom_remote_visible", True),
        "quick_access_remote_visible": _bool_pref(user, "quick_access_remote_visible", False),
        "quick_access_prompt_overrides": clean_quick_access_prompt_overrides(
            getattr(user, "quick_access_prompt_overrides", None)
        ),
    }


def language_preference_patch_fields(user: User) -> dict[str, Any]:
    """PATCH /language-preferences response body."""
    prefs = user_preference_fields(user)
    return {
        "ui_language": prefs["ui_language"],
        "prompt_language": prefs["prompt_language"],
        "ui_version": prefs["ui_version"],
        "match_prompt_to_ui": prefs["match_prompt_to_ui"],
        "bilingual_ui_enabled": prefs["bilingual_ui_enabled"],
        "presenter_ui_locale": prefs["presenter_ui_locale"],
    }


OVERSEAS_CHINESE_UI_LANGUAGE = "zh-tw"
OVERSEAS_CHINESE_PROMPT_LANGUAGE = "zh-hant"


def overseas_registration_ui_language(request_language: str) -> str:
    """Interface language saved for a new overseas account. Chinese becomes Traditional."""
    code = (request_language or "").strip().lower()
    if code == "zh":
        return OVERSEAS_CHINESE_UI_LANGUAGE
    if code in UI_LANGUAGE_CODES:
        return code
    return "en"


def coerce_overseas_ui_language_prefs(user: User) -> bool:
    """Move Simplified Chinese prefs to Traditional Chinese when Simplified is not allowed.

    Returns True when any column changed so callers can persist once.
    """
    if user_allows_simplified_chinese(user):
        return False
    changed = False
    if (user.ui_language or "").lower() == "zh":
        user.ui_language = OVERSEAS_CHINESE_UI_LANGUAGE
        changed = True
    if (user.prompt_language or "").lower() == "zh":
        user.prompt_language = OVERSEAS_CHINESE_PROMPT_LANGUAGE
        changed = True
    presenter = (getattr(user, "presenter_ui_locale", None) or "").lower()
    if presenter == "zh":
        presenter = OVERSEAS_CHINESE_UI_LANGUAGE
        changed = True
    if changed and presenter and presenter == (user.ui_language or "").lower():
        presenter = "en"
    if changed and presenter:
        user.presenter_ui_locale = presenter
    return changed
