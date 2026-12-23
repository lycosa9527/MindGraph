"""Each face-chat 纪要 template has its own prompt and uses qwen3.8-flash."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from routers.api.mindmate_seminar_routes import router
from services.features.mindmate_seminar.face_chat_template_prompts import (
    FACE_CHAT_TEMPLATE_IDS,
    build_face_chat_template_prompt,
    draft_face_chat_template,
)
from services.features.mindmate_seminar.minutes_draft import SEMINAR_MINUTES_MODEL

_TRANSCRIPT = "段艳艳 00:01:09\n确认明天用手机流量。"


def _prompt(template: str, language: str = "zh", transcript: str = _TRANSCRIPT) -> str:
    return build_face_chat_template_prompt(
        template=template,
        language=language,
        speakers="段艳艳、戴亚洁",
        transcript=transcript,
    )


def _mounted_paths() -> set[str]:
    """Paths after included seminar routers pick up the parent prefix."""
    paths: set[str] = set()
    for route in router.routes:
        direct = getattr(route, "path", "")
        if isinstance(direct, str) and direct:
            paths.add(direct)
        candidates = getattr(route, "effective_candidates", None)
        if callable(candidates):
            candidates = candidates()
        if not isinstance(candidates, list):
            continue
        for candidate in candidates:
            mounted = getattr(candidate, "path", "")
            if isinstance(mounted, str) and mounted:
                paths.add(mounted)
    return paths


def test_face_chat_template_route_is_registered() -> None:
    """The review can ask for one template without using the seminar-minutes prompt."""
    assert "/mindmate/seminar/{session_id}/face-chat-template" in _mounted_paths()


def test_each_template_has_its_own_chinese_prompt() -> None:
    """Each template asks for different sections and all see the transcript."""
    jiaoyan = _prompt("jiaoyan")
    graphic = _prompt("graphic")
    study = _prompt("study")
    report = _prompt("report")
    kickoff = _prompt("kickoff")
    meddicc = _prompt("meddicc")
    bant = _prompt("bant")
    assert "教研纪要" in jiaoyan
    assert '"voices"' in jiaoyan
    assert "不要替组里选边" in jiaoyan
    assert "图文总结" in graphic
    assert "conclusions" in graphic
    assert "不要再抄一遍" in graphic
    assert '"items"' in graphic
    assert '"steps"' in graphic
    assert '"todos"' in graphic
    assert "不要照抄口头禅" in graphic
    assert "学习笔记" in study
    assert '"notes"' in study
    assert "不要编一个" in study
    assert "汇报总结" in report
    assert '"risks"' in report
    assert "不要把正常安排写成风险" in report
    assert "项目启动纪要" in kickoff
    assert '"milestone"' in kickoff
    assert "不要装成已经立项" in kickoff
    assert "MEDDICC" in meddicc
    assert '"champion"' in meddicc
    assert "不要评价客户" in meddicc
    assert "BANT" in bant
    assert '"budget"' in bant
    assert "不要打分" in bant
    for prompt in (jiaoyan, graphic, study, report, kickoff, meddicc, bant):
        assert "确认明天用手机流量" in prompt
        assert "段艳艳、戴亚洁" in prompt
        assert "不要开场白" in prompt


def test_english_shell_names_the_output_language() -> None:
    """Japanese keeps English instructions and asks for Japanese output."""
    prompt = _prompt("bant", language="ja")
    assert "Do not score the opportunity" in prompt
    assert "Japanese" in prompt
    assert "只输出 JSON" not in prompt


def test_jiaoyan_prompt_keeps_the_seminar_goal() -> None:
    """The teaching-research minutes can see the goal written before the meeting."""
    prompt = build_face_chat_template_prompt(
        template="jiaoyan",
        language="zh",
        speakers="李俐俐",
        transcript=_TRANSCRIPT,
        topic="两小儿辩日",
        goals=["看学生能不能指出两把尺子"],
    )
    assert "两小儿辩日" in prompt
    assert "看学生能不能指出两把尺子" in prompt


def test_unknown_template_is_rejected() -> None:
    """A template id outside the menu is not sent to the model."""
    with pytest.raises(ValueError, match="template"):
        _prompt("minutes")


def test_prompt_keeps_the_end_of_a_long_transcript() -> None:
    """A long recording keeps the latest lines."""
    head = "甲 00:00:01\n开头。\n" * 20
    tail = "乙 01:09:00\n敲定先由申老师讲。"
    prompt = _prompt("graphic", transcript=head + ("记。\n" * 60_000) + tail)
    assert tail in prompt
    assert "甲 00:00:01" not in prompt


def test_timeline_prompt_writes_a_lead_and_a_paragraph() -> None:
    """时间轴 cards copy a stamp and rewrite the stretch. They do not paste every line."""
    prompt = _prompt("timeline")
    assert "HH:MM:SS" in prompt
    assert "不要逐句复述" in prompt
    assert "确认明天用手机流量" in prompt
    english = _prompt("timeline", language="en")
    assert "Do not retell line by line" in english


def test_live_prompt_asks_for_a_short_slice_summary() -> None:
    """The recording column asks for a summary of this slice, not the spoken lines."""
    prompt = _prompt("live")
    english = _prompt("live", language="en")
    assert "这一小段的小结" in prompt
    assert '"summary"' in prompt
    assert "不要照抄原话" in prompt
    assert "short note for this slice" in english
    assert "Do not copy the spoken lines" in english


def test_verbatim_prompt_keeps_every_line_in_the_output_language() -> None:
    """逐字稿 is translated line by line. Names and stamps stay as spoken."""
    prompt = _prompt("verbatim")
    assert "不要合并" in prompt
    assert "不要翻译" in prompt
    assert "确认明天用手机流量" in prompt
    english = _prompt("verbatim", language="en")
    assert "Do not translate it" in english
    assert "Japanese" not in english


def test_face_chat_audio_route_is_registered() -> None:
    """The recording can be stored beside the original transcript."""
    assert "/mindmate/seminar/{session_id}/face-chat/audio" in _mounted_paths()


def test_template_ids_match_the_review_dropdown() -> None:
    """The server accepts the same six ids the 纪要 menu shows."""
    assert FACE_CHAT_TEMPLATE_IDS == (
        "jiaoyan",
        "graphic",
        "study",
        "report",
        "kickoff",
        "meddicc",
        "bant",
    )


@pytest.mark.asyncio
async def test_draft_calls_qwen38_flash_with_the_template_prompt() -> None:
    """The draft uses the pinned flash model and returns that template's JSON."""
    reply = '{"title":"流量","summary":"明天改用手机。","conclusions":["确认明天用手机流量"],"sections":[]}'
    chat = AsyncMock(return_value=reply)
    with patch("services.features.mindmate_seminar.face_chat_template_prompts.llm_service.chat", chat):
        text = await draft_face_chat_template(
            template="graphic",
            language="zh",
            speakers="段艳艳",
            transcript=_TRANSCRIPT,
            user_id=7,
            organization_id=3,
        )
    assert text == reply
    assert chat.await_args is not None
    kwargs = chat.await_args.kwargs
    assert kwargs["model"] == SEMINAR_MINUTES_MODEL
    assert kwargs["model"] == "qwen3.8-flash"
    assert kwargs["request_type"] == "mindmate"
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["use_knowledge_base"] is False
    assert kwargs["endpoint_path"].endswith("/face-chat-template")
    assert "图文总结" in kwargs["prompt"]


@pytest.mark.asyncio
async def test_draft_strips_a_json_fence_and_rejects_blank() -> None:
    """A fenced reply is unwrapped. A blank completion is a failure."""
    fenced = AsyncMock(return_value='```json\n{"title":"流量"}\n```')
    with patch("services.features.mindmate_seminar.face_chat_template_prompts.llm_service.chat", fenced):
        text = await draft_face_chat_template(
            template="study",
            language="zh",
            speakers="",
            transcript=_TRANSCRIPT,
            user_id=7,
            organization_id=None,
        )
    assert text == '{"title":"流量"}'
    blank = AsyncMock(return_value="   ")
    with patch("services.features.mindmate_seminar.face_chat_template_prompts.llm_service.chat", blank):
        with pytest.raises(ValueError, match="empty_reply"):
            await draft_face_chat_template(
                template="study",
                language="en",
                speakers="",
                transcript=_TRANSCRIPT,
                user_id=7,
                organization_id=None,
            )
