"""
MindMate Start variables for the signed-in user's output language.

The chatflow reads ``mg_output_language_name`` (English name, such as
``Japanese``). Overseas accounts never receive Simplified Chinese: ``zh``
becomes ``Traditional Chinese``.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select

from models.domain.auth import User
from utils.chinese_language_policy import (
    bind_simplified_chinese_policy,
    canonical_generation_language,
    effective_language_for_thinking_user,
)
from utils.db.session_open import system_rls_session
from utils.prompt_output_languages import (
    OUTPUT_LANGUAGE_ENGLISH_NAMES,
    is_prompt_output_language,
)

OUTPUT_LANGUAGE_NAME_KEY = "mg_output_language_name"

_UI_TO_PROMPT = {"zh-tw": "zh-hant"}


def _match_prompt_to_ui(user: Any) -> bool:
    """True when output language should follow the interface language."""
    value = getattr(user, "match_prompt_to_ui", True)
    if value is None:
        return True
    return bool(value)


def _prompt_code_for_ui(ui_language: str) -> Optional[str]:
    """Map an interface locale onto a prompt-output code, when one exists."""
    normalized = ui_language.strip().lower().replace("_", "-")
    mapped = _UI_TO_PROMPT.get(normalized, normalized)
    if is_prompt_output_language(mapped):
        return mapped
    return None


def requested_output_language(user: Any) -> str:
    """
    Output-language code from the user row, before the overseas script rule.

    ``match_prompt_to_ui`` uses the interface language. An explicit prompt
    language wins when that switch is off. Missing values fall back to ``zh``.
    """
    if user is None:
        return "zh"
    prompt = str(getattr(user, "prompt_language", None) or "").strip().lower()
    if _match_prompt_to_ui(user):
        ui_language = str(getattr(user, "ui_language", None) or "").strip()
        mapped = _prompt_code_for_ui(ui_language) if ui_language else None
        if mapped:
            return mapped
    if prompt and is_prompt_output_language(prompt):
        return prompt
    return "zh"


def output_language_pair_for_user(user: Any) -> tuple[str, str]:
    """Registry code and English name. Overseas ``zh`` is Traditional Chinese."""
    code = effective_language_for_thinking_user(user, requested_output_language(user))
    if not is_prompt_output_language(code):
        code = "en"
    name = OUTPUT_LANGUAGE_ENGLISH_NAMES.get(code, "English")
    return code, name


def account_output_language(user: Any) -> str:
    """Registry code this account's AI text is written in."""
    return output_language_pair_for_user(user)[0]


def apply_output_language_inputs(inputs: dict[str, Any], user: Any) -> None:
    """Overwrite the language name. No user drops it so the chatflow default applies."""
    bind_simplified_chinese_policy(user)
    if user is None:
        inputs.pop(OUTPUT_LANGUAGE_NAME_KEY, None)
        return
    inputs[OUTPUT_LANGUAGE_NAME_KEY] = output_language_pair_for_user(user)[1]


def apply_turn_output_language(inputs: dict[str, Any], user: Any, language: Optional[str]) -> None:
    """Account language, replaced when this turn names a registry code.

    Overseas accounts still cannot receive Simplified Chinese.
    """
    apply_output_language_inputs(inputs, user)
    text = (language or "").strip().lower().replace("_", "-")
    if not text:
        return
    raw = canonical_generation_language(text)
    if not is_prompt_output_language(raw):
        return
    code = effective_language_for_thinking_user(user, raw)
    if not is_prompt_output_language(code):
        code = "en"
    inputs[OUTPUT_LANGUAGE_NAME_KEY] = OUTPUT_LANGUAGE_ENGLISH_NAMES.get(code, "English")


async def _user_for_output_language(user_id: Optional[int]) -> Optional[User]:
    """Load one user row, or None when the id is missing."""
    if user_id is None or int(user_id) <= 0:
        return None
    async with system_rls_session() as db:
        result = await db.execute(select(User).where(User.id == int(user_id)))
        return result.scalar_one_or_none()


async def bind_simplified_chinese_policy_for_user_id(user_id: Optional[int]) -> None:
    """Bind the overseas policy for a request authenticated by API key, not by the user."""
    bind_simplified_chinese_policy(await _user_for_output_language(user_id))


async def account_output_language_for_user_id(user_id: Optional[int]) -> str:
    """Output language for a background job. Binds the overseas policy for the caller."""
    user = await _user_for_output_language(user_id)
    bind_simplified_chinese_policy(user)
    return account_output_language(user)


async def apply_output_language_inputs_for_user_id(
    inputs: dict[str, Any],
    user_id: Optional[int],
) -> None:
    """Load the user and overwrite the language Start variables."""
    apply_output_language_inputs(inputs, await _user_for_output_language(user_id))
