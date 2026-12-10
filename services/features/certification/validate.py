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
    return value.strip()[:limit]


def clean_question(raw: dict[str, Any]) -> dict[str, Any] | None:
    """A bank row, or None when the payload cannot be shuffled safely."""
    topic = _clean_text(raw.get("topic"), 20)
    family_key = _clean_text(raw.get("family_key"), 40)
    stem_zh = _clean_text(raw.get("stem_zh"), 400)
    stem_en = _clean_text(raw.get("stem_en"), 400)
    if topic not in TOPICS or not family_key or not stem_zh or not stem_en:
        return None
    if not text_allows_shuffle(stem_zh) or not text_allows_shuffle(stem_en):
        return None
    raw_choices = raw.get("choices")
    if not isinstance(raw_choices, list) or not _CHOICE_MIN <= len(raw_choices) <= _CHOICE_MAX:
        return None
    choices: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_choices):
        if not isinstance(item, dict):
            return None
        zh_text = _clean_text(item.get("zh"), 200)
        en_text = _clean_text(item.get("en"), 200) or zh_text
        if not zh_text or not text_allows_shuffle(zh_text) or not text_allows_shuffle(en_text):
            return None
        if zh_text.casefold() in seen:
            return None
        seen.add(zh_text.casefold())
        choices.append({"id": f"c{index + 1}", "zh": zh_text, "en": en_text})
    correct_index = raw.get("correct_index")
    if not isinstance(correct_index, int) or not 0 <= correct_index < len(choices):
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


def clean_blueprint(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Pass mark, time limit, and one draw count per topic."""
    pass_percent = _real_int(raw.get("pass_percent"))
    time_limit = _real_int(raw.get("time_limit_seconds"))
    theory_count = _real_int(raw.get("theory_count"))
    platform_count = _real_int(raw.get("platform_count"))
    if pass_percent is None or time_limit is None or theory_count is None or platform_count is None:
        return None
    if not 1 <= pass_percent <= 100:
        return None
    if not 60 <= time_limit <= 7200:
        return None
    if not 1 <= theory_count <= 20 or not 1 <= platform_count <= 20:
        return None
    return {
        "pass_percent": pass_percent,
        "time_limit_seconds": time_limit,
        "slots": [
            {"topic": "theory", "count": theory_count},
            {"topic": "platform", "count": platform_count},
        ],
    }
