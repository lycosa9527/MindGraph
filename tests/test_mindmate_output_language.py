"""MindMate output-language Start variables."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from models.domain.mindbot_config import OrganizationMindbotConfig
from services.dify.output_language_inputs import (
    apply_output_language_inputs,
    apply_turn_output_language,
    output_language_pair_for_user,
)
from services.mindbot.dify.runtime_client import mindbot_dify_chat_inputs
from tests.typing_helpers import as_type
from utils.chinese_language_policy import clear_simplified_chinese_policy


def _user(**fields: object) -> SimpleNamespace:
    """Stand-in user row."""
    defaults: dict[str, object] = {
        "ui_language": "zh",
        "prompt_language": "zh",
        "match_prompt_to_ui": True,
        "allows_simplified_chinese": True,
    }
    defaults.update(fields)
    return SimpleNamespace(**defaults)


def test_match_ui_uses_interface_language() -> None:
    """Interface language wins while match-to-UI is on, including Traditional."""
    simplified = output_language_pair_for_user(_user(ui_language="zh", prompt_language="en"))
    traditional = output_language_pair_for_user(_user(ui_language="zh-tw", prompt_language="en"))
    assert simplified == ("zh", "Simplified Chinese")
    assert traditional == ("zh-hant", "Traditional Chinese")


def test_explicit_prompt_language_when_match_is_off() -> None:
    """A saved prompt language is sent when it is not tied to the interface."""
    pair = output_language_pair_for_user(_user(match_prompt_to_ui=False, ui_language="zh", prompt_language="ja"))
    assert pair == ("ja", "Japanese")


def test_overseas_simplified_becomes_traditional() -> None:
    """Overseas accounts keep English, and Simplified Chinese becomes Traditional."""
    user = _user(ui_language="zh", allows_simplified_chinese=False)
    assert output_language_pair_for_user(user) == ("zh-hant", "Traditional Chinese")
    english = _user(
        match_prompt_to_ui=False,
        prompt_language="en",
        allows_simplified_chinese=False,
    )
    assert output_language_pair_for_user(english) == ("en", "English")


def test_explicit_turn_language_overrides_the_account() -> None:
    """A registry code on the turn is the language MindMate writes in."""
    inputs: dict[str, object] = {}
    apply_turn_output_language(inputs, _user(ui_language="en", prompt_language="en"), "ja")
    assert inputs == {"mg_output_language_name": "Japanese"}
    clear_simplified_chinese_policy()


def test_explicit_turn_language_overseas_simplified_becomes_traditional() -> None:
    """An overseas account cannot ask this turn for Simplified Chinese."""
    inputs: dict[str, object] = {}
    apply_turn_output_language(inputs, _user(allows_simplified_chinese=False, ui_language="en"), "zh")
    assert inputs == {"mg_output_language_name": "Traditional Chinese"}
    clear_simplified_chinese_policy()


def test_traditional_tag_on_a_turn_is_traditional_chinese() -> None:
    """A zh-tw tag is the Traditional Chinese registry name."""
    inputs: dict[str, object] = {}
    apply_turn_output_language(inputs, _user(ui_language="en", prompt_language="en"), "zh-tw")
    assert inputs == {"mg_output_language_name": "Traditional Chinese"}
    clear_simplified_chinese_policy()


def test_invalid_turn_language_keeps_the_account() -> None:
    """An unknown code leaves the account language in place."""
    inputs: dict[str, object] = {}
    apply_turn_output_language(inputs, _user(ui_language="en", prompt_language="en"), "not-a-language")
    assert inputs == {"mg_output_language_name": "English"}
    clear_simplified_chinese_policy()


def test_apply_overwrites_spoofed_keys_and_drops_them_without_a_user() -> None:
    """A browser-supplied language name cannot override the account."""
    inputs: dict[str, object] = {"mg_output_language_name": "spoof"}
    apply_output_language_inputs(inputs, _user(ui_language="en", prompt_language="zh"))
    assert inputs == {"mg_output_language_name": "English"}
    clear_simplified_chinese_policy()
    empty: dict[str, object] = {"mg_output_language_name": "Simplified Chinese"}
    apply_output_language_inputs(empty, None)
    assert "mg_output_language_name" not in empty


@pytest.mark.asyncio
async def test_mindbot_always_sends_simplified_chinese(monkeypatch: pytest.MonkeyPatch) -> None:
    """MindBot serves mainland DingTalk schools, so a spoofed name is replaced with Simplified Chinese."""

    async def _org(_organization_id: int) -> None:
        return None

    monkeypatch.setattr("services.dify.org_dify_inputs._organization_for_persona", _org)

    cfg = as_type(
        SimpleNamespace(
            id=11,
            organization_id=5,
            use_org_dify_settings=True,
            dify_api_base_url="https://stored.example/v1",
            dify_api_key="stored-key",
            dify_timeout_seconds=300,
            dify_inputs_json='{"mg_output_language_name": "English"}',
        ),
        OrganizationMindbotConfig,
    )
    inputs = await mindbot_dify_chat_inputs(
        cfg,
        dify_user_id="mindbot_5_staff",
        dify_conversation_id=None,
    )
    assert inputs["mg_output_language_name"] == "Simplified Chinese"
