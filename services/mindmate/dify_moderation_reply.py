"""Replace Dify keyword-moderation presets with a MindMate reply.

Dify input moderation answers with a short preset such as ``换个话题吧！``.
MindMate tells the user the prompt contains sensitive information and asks
them to adjust it and send again.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Optional, cast

from models.domain.api_locale import API_MESSAGE_LOCALE_SET, resolve_request_language_header
from models.domain.messages import Language, Messages

_PRESET_STEMS = frozenset({"换个话题吧"})
_PRESET_TRAIL = "!！.。~～ "


def moderation_reply_language(raw: Optional[str]) -> Language:
    """Map a UI or prompt language code onto an API message locale."""
    resolved = resolve_request_language_header(raw)
    if resolved in API_MESSAGE_LOCALE_SET:
        return cast(Language, resolved)
    return "en"


def sensitive_prompt_reply(lang: Language) -> str:
    """User-facing MindMate reply when Dify blocks a prompt."""
    return Messages.success("mindmate_sensitive_prompt", lang=lang)


def is_dify_sensitive_preset(text: str) -> bool:
    """True when ``text`` is only Dify's keyword-moderation preset."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    return cleaned.rstrip(_PRESET_TRAIL) in _PRESET_STEMS


def rewrite_dify_moderation_answer(text: str, lang: Language) -> str:
    """Swap a Dify moderation preset for the MindMate sensitive-prompt reply."""
    if is_dify_sensitive_preset(text):
        return sensitive_prompt_reply(lang)
    return text


def rewrite_dify_history_answers(rows: object, lang: Language) -> None:
    """Rewrite stored Dify answers in a ``/messages`` payload, in place."""
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        answer = row.get("answer")
        if isinstance(answer, str):
            row["answer"] = rewrite_dify_moderation_answer(answer, lang)
