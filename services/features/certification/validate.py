"""Author input checks for the question bank and the exam blueprint."""

from __future__ import annotations

from typing import Any

from services.features.certification.draw import TOPICS

_BANNED_PHRASES = (
    "以上都",
    "以上皆",
    "all of the above",
    "none of the above",
    "both a and",
    "a 和 b",
    "a和b",
)
_CHOICE_MIN = 2
_CHOICE_MAX = 6


def text_allows_shuffle(value: str) -> bool:
    """False when the wording only makes sense in a fixed letter position."""
    folded = value.casefold()
    return not any(phrase in folded for phrase in _BANNED_PHRASES)


def _clean_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    return text if len(text) <= limit else ""


def _clean_choices(raw_choices: object) -> list[dict[str, str]] | None:
    if not isinstance(raw_choices, list) or not _CHOICE_MIN <= len(raw_choices) <= _CHOICE_MAX:
        return None
    choices: list[dict[str, str]] = []
    for index, item in enumerate(raw_choices):
        if not isinstance(item, dict):
            return None
        zh_text = _clean_text(item.get("zh"), 200)
        en_text = _clean_text(item.get("en") or zh_text, 200)
        if not all(text and text_allows_shuffle(text) for text in (zh_text, en_text)):
            return None
        choices.append({"id": f"c{index + 1}", "zh": zh_text, "en": en_text})
    for language in ("zh", "en"):
        if len({choice[language].casefold() for choice in choices}) != len(choices):
            return None
    return choices


def clean_question(raw: dict[str, Any]) -> dict[str, Any] | None:
    """A bank row, or None when the payload cannot be shuffled safely."""
    topic = _clean_text(raw.get("topic"), 20)
    family_key = _clean_text(raw.get("family_key"), 40)
    stem_zh = _clean_text(raw.get("stem_zh"), 400)
    stem_en = _clean_text(raw.get("stem_en") or stem_zh, 400)
    if topic not in TOPICS or not family_key or not stem_zh or not stem_en:
        return None
    if not text_allows_shuffle(stem_zh) or not text_allows_shuffle(stem_en):
        return None
    choices = _clean_choices(raw.get("choices"))
    correct_index = _real_int(raw.get("correct_index"))
    if not choices or correct_index is None or not 0 <= correct_index < len(choices):
        return None
    return {
        "topic": topic,
        "family_key": family_key,
        "stem": {"zh": stem_zh, "en": stem_en},
        "choices": choices,
        "correct_choice_id": choices[correct_index]["id"],
    }


def _real_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def clean_blueprint(raw: dict[str, Any]) -> dict[str, int] | None:
    """Validate the two editable certificate exam settings."""
    pass_percent = _real_int(raw.get("pass_percent"))
    time_limit = _real_int(raw.get("time_limit_seconds"))
    if pass_percent is None or time_limit is None:
        return None
    if not 1 <= pass_percent <= 100:
        return None
    if not 60 <= time_limit <= 7200:
        return None
    return {"pass_percent": pass_percent, "time_limit_seconds": time_limit}
