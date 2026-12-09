"""Saving a course title or description in one language must not overwrite the other."""

from services.features.training.courses.repository import merge_bilingual

STORED = {"zh": "双气泡图入门", "en": "Double bubble basics"}


def test_repeating_either_language_keeps_both() -> None:
    """Autosave sends the title shown in the editor; that repeats one stored language."""
    assert merge_bilingual("双气泡图入门", STORED, "zh") == STORED
    assert merge_bilingual(" Double bubble basics ", STORED, "en") == STORED


def test_a_string_writes_only_the_editor_language() -> None:
    """A Chinese editor changes the Chinese text; the English text stays."""
    assert merge_bilingual("新标题", STORED, "zh") == {"zh": "新标题", "en": "Double bubble basics"}
    assert merge_bilingual("New title", STORED, "en-US") == {"zh": "双气泡图入门", "en": "New title"}
    assert merge_bilingual("  ", STORED, "zh") == STORED


def test_the_other_language_follows_while_it_is_empty_or_a_copy() -> None:
    """A course written in one language shows that text in both until it is translated."""
    assert merge_bilingual("新课", {"zh": "", "en": ""}, "zh") == {"zh": "新课", "en": "新课"}
    assert merge_bilingual("改名", {"zh": "旧", "en": "旧"}, "zh") == {"zh": "改名", "en": "改名"}


def test_a_dict_writes_each_given_language() -> None:
    """Only the languages present in the dict change."""
    assert merge_bilingual({"zh": "新", "en": "New"}, STORED, "zh") == {"zh": "新", "en": "New"}
    assert merge_bilingual({"en": "New"}, STORED, "zh") == {"zh": "双气泡图入门", "en": "New"}
