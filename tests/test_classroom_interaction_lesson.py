"""The classroom page model writes narration. The open map stays in the existing page."""

from __future__ import annotations

import pytest

from services.classroom_interaction_lesson import (
    LessonBranchLine,
    LessonEdgeOutline,
    LessonNodeOutline,
    LessonPageInput,
    extract_lesson_script,
    lesson_script_messages,
)


def _spec() -> LessonPageInput:
    return LessonPageInput(
        language="zh",
        stage="高中",
        subject="信息技术",
        lesson_kind="新授课",
        notes="用食堂菜单举例",
        title="机器学习——一课一图",
        activities=("guide", "draw"),
        nodes=(
            LessonNodeOutline("topic", "机器学习", True),
            LessonNodeOutline("a", "数据", False),
        ),
        edges=(LessonEdgeOutline("topic", "a"),),
    )


def test_prompt_asks_for_narration_and_carries_the_form() -> None:
    """The dedicated model sees the form and must not write the page."""
    system, user = lesson_script_messages(_spec())
    assert "HTML" in system
    assert "overview" in system
    assert "sparks" in system
    assert "信息技术" in user
    assert "用食堂菜单举例" in user
    assert "机器学习——一课一图" in user
    assert '"id": "a"' in user
    assert '"topic": false' in user


def test_extract_lesson_script_strips_a_fence_and_unknown_nodes() -> None:
    """A fenced object is kept, and ids that are not on the map are dropped."""
    raw = """```json
{"overview":"先看整体","branches":[{"id":"a","narration":"数据这一支"},{"id":"nope","narration":"无关"}],"sparks":["还能想到什么？","和食堂有什么关系？"],"drawHint":"自己画","note":"用食堂"}
```"""
    script = extract_lesson_script(raw, _spec())
    assert script.overview == "先看整体"
    assert script.branches == (LessonBranchLine("a", "数据这一支"),)
    assert script.sparks == ("还能想到什么？", "和食堂有什么关系？")
    assert script.draw_hint == "自己画"
    assert script.note == "用食堂"


def test_extract_lesson_script_rejects_prose() -> None:
    """A reply that is not a narration object is not used."""
    with pytest.raises(ValueError, match="no_script"):
        extract_lesson_script("这是讲解，不是对象。", _spec())
