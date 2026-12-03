"""Pinned seminar brief rewrite: goals and materials can change after start."""

from datetime import UTC, datetime

from models.domain.mindmate_seminar import MindmateSeminarMember
from services.features.mindmate_seminar.brief_edit import (
    brief_visibility_lines,
    format_brief_roster_line,
    normalize_brief_lines,
    rewrite_seminar_brief_text,
)
from services.features.mindmate_seminar.member_record import roster_seat_needs_brief_sync


_SEED = """[[seminar-brief]]
教研主题
测试

教研目标
1. 目标1
2. 目标2

参与人员
跨校教研
1. 王雅萱（组长）
2. 董长华（教研员）

资源准备
1. 框架.pdf
"""


def test_rewrite_replaces_goals_and_keeps_people() -> None:
    """Topic, visibility, and member lines stay; only the goal list changes."""
    text = rewrite_seminar_brief_text(_SEED, ["新的目标"], ["框架.pdf"])
    assert text is not None
    assert "教研主题\n测试" in text
    assert "1. 新的目标" in text
    assert "目标1" not in text
    assert "1. 王雅萱（组长）" in text
    assert "跨校教研" in text
    assert text.startswith("[[seminar-brief]]")


def test_rewrite_drops_empty_optional_sections() -> None:
    """Clearing goals and materials removes those headings from the card text."""
    text = rewrite_seminar_brief_text(_SEED, [], [])
    assert text is not None
    assert "教研目标" not in text
    assert "资源准备" not in text
    assert "参与人员" in text


def test_rewrite_keeps_english_headings() -> None:
    """An English seed stays in English when the host edits it."""
    text = rewrite_seminar_brief_text(
        "Seminar topic\nLesson\n\nParticipants\nSchool",
        ["One goal"],
        [],
    )
    assert text is not None
    assert text.startswith("Seminar topic\nLesson")
    assert "Seminar goals\n1. One goal" in text
    assert "Participants\nSchool" in text
    assert "教研" not in text


def test_rewrite_renames_the_topic_and_keeps_materials() -> None:
    """Omitting materials leaves the file list in place while the topic changes."""
    text = rewrite_seminar_brief_text(_SEED, ["目标1"], None, "新主题")
    assert text is not None
    assert "教研主题\n新主题" in text
    assert "资源准备\n1. 框架.pdf" in text
    assert "1. 王雅萱（组长）" in text


def test_rewrite_ignores_chat() -> None:
    """Ordinary messages are not brief cards."""
    assert rewrite_seminar_brief_text("hello", ["目标"], []) is None


def test_normalize_brief_lines_rejects_a_line_past_the_cap() -> None:
    """A single goal cannot exceed the row limit."""
    assert normalize_brief_lines(["ok", "x" * 201], limit=12, max_len=200) is None
    assert normalize_brief_lines(["  one  ", ""], limit=12, max_len=200) == ["one"]


def test_rewrite_replaces_people_and_keeps_goals() -> None:
    """A later invite list overwrites the snapshot without dropping goals."""
    text = rewrite_seminar_brief_text(
        _SEED,
        people=["跨校教研", "1. 吴浪松（组长）", "2. 方健姣（观摩学习）"],
    )
    assert text is not None
    assert "1. 目标1" in text
    assert "1. 吴浪松（组长）" in text
    assert "2. 方健姣（观摩学习）" in text
    assert "王雅萱" not in text
    assert "董长华" not in text
    assert "资源准备\n1. 框架.pdf" in text


def _seat(*, accepted: bool = True, left: bool = False, role: str = "observer") -> MindmateSeminarMember:
    return MindmateSeminarMember(
        session_id="sess",
        user_id=2,
        joined_at=datetime.now(tz=UTC),
        seminar_role=role,
        accepted=accepted,
        invited=True,
        left_at=datetime.now(tz=UTC) if left else None,
    )


def test_repeat_join_leaves_the_pinned_brief_alone() -> None:
    """A reconnect that does not change the seat must not rewrite 教研信息."""
    assert roster_seat_needs_brief_sync(_seat(), is_owner=False) is False
    assert roster_seat_needs_brief_sync(_seat(role="leader"), is_owner=True) is False


def test_join_rewrites_the_brief_when_the_seat_changes() -> None:
    """A new seat, a return, a consent flip, or a missing leader updates the card."""
    assert roster_seat_needs_brief_sync(None, is_owner=False) is True
    assert roster_seat_needs_brief_sync(_seat(left=True), is_owner=False) is True
    assert roster_seat_needs_brief_sync(_seat(accepted=False), is_owner=False) is True
    assert roster_seat_needs_brief_sync(_seat(role="observer"), is_owner=True) is True


def test_format_brief_roster_line_marks_pending_consent() -> None:
    """Cross-school invites keep the awaiting-consent tag on the card."""
    assert format_brief_roster_line(3, "韦老师", "observer", True, "zh") == ("3. 韦老师（观摩学习）（待对方同意）")
    assert brief_visibility_lines(["跨校教研", "1. 吴浪松（组长）"]) == ["跨校教研"]
