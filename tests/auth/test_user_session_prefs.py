"""Session preference payload used by login / register /me."""

import pytest
from pydantic import ValidationError

from models.domain.auth import User
from models.requests.requests_auth import DiagramPreferencesUpdate, LanguagePreferencesUpdate
from routers.auth.user_session_prefs import (
    coerce_overseas_ui_language_prefs,
    language_preference_patch_fields,
    overseas_registration_ui_language,
    user_preference_fields,
)


def test_user_preference_fields_include_ui_version_and_languages() -> None:
    """Login JSON must carry every persisted personalization column."""
    user = User(id=7, password_hash="x")
    user.ui_language = "zh"
    user.prompt_language = "zh"
    user.ui_version = "chinese"
    user.match_prompt_to_ui = False
    user.bilingual_ui_enabled = True
    user.presenter_ui_locale = "en"
    user.allows_simplified_chinese = True
    user.education_stage = "高中"
    user.ai_content_level = "university"
    user.v3_ribbon_classic = True
    user.v3_ribbon_tab = "design"
    user.classroom_remote_visible = False
    user.quick_access_remote_visible = True
    user.quick_access_prompt_overrides = {
        "landing.international.example1": "  photosynthesis map  ",
        "other": "skip",
    }
    payload = user_preference_fields(user)
    assert payload["ui_language"] == "zh"
    assert payload["prompt_language"] == "zh"
    assert payload["ui_version"] == "chinese"
    assert payload["match_prompt_to_ui"] is False
    assert payload["bilingual_ui_enabled"] is True
    assert payload["presenter_ui_locale"] == "en"
    assert payload["allows_simplified_chinese"] is True
    assert payload["education_stage"] == "高中"
    assert payload["ai_content_level"] == "university"
    assert payload["v3_ribbon_classic"] is True
    assert payload["v3_ribbon_tab"] == "design"
    assert payload["classroom_remote_visible"] is False
    assert payload["quick_access_remote_visible"] is True
    assert payload["quick_access_prompt_overrides"] == {
        "landing.international.example1": "photosynthesis map",
    }


def test_user_preference_fields_defaults_when_unset() -> None:
    """Unset optional prefs stay None; boolean flags keep model defaults."""
    user = User(id=1, password_hash="x")
    payload = user_preference_fields(user)
    assert payload["ui_language"] is None
    assert payload["prompt_language"] is None
    assert payload["match_prompt_to_ui"] is True
    assert payload["bilingual_ui_enabled"] is False
    assert payload["presenter_ui_locale"] is None
    assert payload["allows_simplified_chinese"] is True
    assert "ui_version" in payload
    assert "education_stage" in payload
    assert "ai_content_level" in payload
    assert payload["v3_ribbon_classic"] is False
    assert payload["v3_ribbon_tab"] is None
    assert payload["classroom_remote_visible"] is True
    assert payload["quick_access_remote_visible"] is False
    assert not payload["quick_access_prompt_overrides"]


def test_language_preference_patch_fields_are_the_settings_subset() -> None:
    """PATCH response omits diagram prefs and keeps language columns."""
    user = User(id=7, password_hash="x")
    user.ui_language = "zh"
    user.prompt_language = "zh"
    user.ui_version = "chinese"
    user.match_prompt_to_ui = False
    user.bilingual_ui_enabled = True
    user.presenter_ui_locale = "ja"
    user.education_stage = "高中"
    payload = language_preference_patch_fields(user)
    assert set(payload) == {
        "ui_language",
        "prompt_language",
        "ui_version",
        "match_prompt_to_ui",
        "bilingual_ui_enabled",
        "presenter_ui_locale",
    }
    assert payload["ui_language"] == "zh"
    assert payload["ui_version"] == "chinese"
    assert payload["bilingual_ui_enabled"] is True
    assert payload["presenter_ui_locale"] == "ja"


def test_coerce_overseas_moves_simplified_to_traditional(monkeypatch: pytest.MonkeyPatch) -> None:
    """Overseas Simplified Chinese becomes Traditional, and the presenter stays distinct."""
    monkeypatch.setattr("utils.chinese_language_policy.overseas_simplified_chinese_enabled", lambda: False)
    user = User(id=3, password_hash="x")
    user.allows_simplified_chinese = False
    user.ui_language = "zh"
    user.prompt_language = "zh"
    user.presenter_ui_locale = "zh"
    assert coerce_overseas_ui_language_prefs(user) is True
    assert user.ui_language == "zh-tw"
    assert user.prompt_language == "zh-hant"
    assert user.presenter_ui_locale == "en"

    english = User(id=4, password_hash="x")
    english.allows_simplified_chinese = False
    english.ui_language = "en"
    english.prompt_language = "zh"
    english.presenter_ui_locale = "zh"
    assert coerce_overseas_ui_language_prefs(english) is True
    assert english.ui_language == "en"
    assert english.prompt_language == "zh-hant"
    assert english.presenter_ui_locale == "zh-tw"


def test_overseas_registration_ui_language() -> None:
    """A Chinese sign-up page saves Traditional Chinese. Other supported pages keep their language."""
    assert overseas_registration_ui_language("zh") == "zh-tw"
    assert overseas_registration_ui_language("zh-tw") == "zh-tw"
    assert overseas_registration_ui_language("ja") == "ja"
    assert overseas_registration_ui_language("zzz") == "en"


def test_language_preferences_accepts_bilingual_fields() -> None:
    """PATCH body accepts bilingual chrome prefs with a UI locale presenter."""
    body = LanguagePreferencesUpdate.model_validate({"bilingual_ui_enabled": True, "presenter_ui_locale": "JA"})
    assert body.bilingual_ui_enabled is True
    assert body.presenter_ui_locale == "ja"


def test_language_preferences_rejects_unknown_presenter_locale() -> None:
    """Unknown presenter locales fail validation instead of being stored."""
    with pytest.raises(ValidationError):
        LanguagePreferencesUpdate.model_validate({"presenter_ui_locale": "zzz"})


def test_diagram_preferences_accepts_v3_ribbon_fields() -> None:
    """V3 ribbon height and last tab can PATCH without 学段."""
    body = DiagramPreferencesUpdate.model_validate({"v3_ribbon_classic": True, "v3_ribbon_tab": "Design"})
    assert body.v3_ribbon_classic is True
    assert body.v3_ribbon_tab == "edit"
    assert "education_stage" not in body.model_fields_set
    draw = DiagramPreferencesUpdate.model_validate({"v3_ribbon_tab": "draw"})
    assert draw.v3_ribbon_tab == "edit"
    learn = DiagramPreferencesUpdate.model_validate({"v3_ribbon_tab": "learn"})
    assert learn.v3_ribbon_tab == "teaching"
    ai = DiagramPreferencesUpdate.model_validate({"v3_ribbon_tab": "ai"})
    assert ai.v3_ribbon_tab == "ai"
    advanced = DiagramPreferencesUpdate.model_validate({"v3_ribbon_tab": "advanced"})
    assert advanced.v3_ribbon_tab == "advanced"


def test_diagram_preferences_accepts_classroom_remote_visible() -> None:
    """Classroom remote open state can PATCH without 学段."""
    body = DiagramPreferencesUpdate.model_validate({"classroom_remote_visible": False})
    assert body.classroom_remote_visible is False
    assert "education_stage" not in body.model_fields_set


def test_diagram_preferences_accepts_quick_access_remote_visible() -> None:
    """Quick-access remote open state can PATCH without 学段."""
    body = DiagramPreferencesUpdate.model_validate({"quick_access_remote_visible": True})
    assert body.quick_access_remote_visible is True
    assert "education_stage" not in body.model_fields_set


def test_diagram_preferences_keeps_custom_quick_access_prompts() -> None:
    """Custom inspiration text is stored; blanks and unknown keys are dropped."""
    body = DiagramPreferencesUpdate.model_validate(
        {
            "quick_access_prompt_overrides": {
                "landing.international.example2": "  custom prompt  ",
                "landing.international.example3": "   ",
                "not-a-prompt": "skip",
            }
        }
    )
    assert body.quick_access_prompt_overrides == {
        "landing.international.example2": "custom prompt",
    }
    assert "education_stage" not in body.model_fields_set


def test_diagram_preferences_rejects_unknown_v3_ribbon_tab() -> None:
    """Unknown ribbon tabs fail validation instead of being stored."""
    with pytest.raises(ValidationError):
        DiagramPreferencesUpdate.model_validate({"v3_ribbon_tab": "favorites"})
