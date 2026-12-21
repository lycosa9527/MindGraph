"""Archived MindMate replies get a short document title, not 基本信息.docx."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import pytest
from docx import Document

from services.mindmate.reply_docx import (
    _fallback_title,
    build_archived_reply_docx,
    resolve_reply_docx_stem,
)
from services.mindmate.reply_markdown_docx import reply_docx_filename


def test_lesson_name_line_becomes_the_stem() -> None:
    """A 课例名称 field is more specific than the 基本信息 heading."""
    source = "## 基本信息\n课例名称：小数的意义\n学段年级：四年级"
    assert reply_docx_filename(source, "研讨文档") == "小数的意义.docx"


@pytest.mark.asyncio
async def test_specific_title_does_not_call_the_model() -> None:
    """《课名》教学设计 is enough; skip the extra LLM round-trip."""
    with patch("services.mindmate.reply_docx.llm_service.chat", AsyncMock()) as chat:
        stem = await resolve_reply_docx_stem(
            "# 基本信息\n\n《勾股定理》教学设计\n",
            fallback="研讨文档",
            user_id=4,
            organization_id=1,
        )
    assert stem == "勾股定理教学设计"
    chat.assert_not_called()


@pytest.mark.asyncio
async def test_generic_heading_asks_the_model_for_a_short_title() -> None:
    """When the body has no lesson title, a short model title is used."""
    with patch(
        "services.mindmate.reply_docx.llm_service.chat",
        AsyncMock(return_value="直角三角形面积关系"),
    ) as chat:
        stem = await resolve_reply_docx_stem(
            "# 基本信息\n",
            fallback="研讨文档",
            user_id=4,
            organization_id=1,
        )
    assert stem == "直角三角形面积关系"
    chat.assert_awaited_once()


@pytest.mark.asyncio
async def test_numbered_section_asks_for_a_summary_title() -> None:
    """A numbered clause is a section, so the model supplies the file name."""
    source = "# 一、核心教学定位：从记忆特性走向理解\n\n记忆不是目的，理解才是。\n"
    with patch(
        "services.mindmate.reply_docx.llm_service.chat",
        AsyncMock(return_value="从记忆走向理解"),
    ) as chat:
        stem = await resolve_reply_docx_stem(
            source,
            fallback="教学设计",
            hint="帮我写这份教学设计",
            user_id=4,
            organization_id=1,
        )
    assert stem == "从记忆走向理解"
    chat.assert_awaited_once()
    sent = chat.await_args
    assert sent is not None
    prompt = str(sent.kwargs["prompt"])
    assert "从记忆特性走向理解" in prompt
    assert "帮我写这份教学设计" in prompt


@pytest.mark.asyncio
async def test_section_label_from_the_model_is_discarded() -> None:
    """A model reply that is still a section label does not become the filename."""
    with patch(
        "services.mindmate.reply_docx.llm_service.chat",
        AsyncMock(return_value="一、基本信息"),
    ):
        stem = await resolve_reply_docx_stem(
            "# 基本信息\n",
            fallback="教学设计",
            user_id=4,
            organization_id=1,
        )
    assert stem == "教学设计"


@pytest.mark.asyncio
async def test_model_title_keeps_a_trailing_period_and_a_label() -> None:
    """The model may wrap the title; the filename is the phrase itself."""
    with patch(
        "services.mindmate.reply_docx.llm_service.chat",
        AsyncMock(return_value="标题：从记忆走向理解。"),
    ):
        stem = await resolve_reply_docx_stem(
            "# 基本信息\n",
            fallback="教学设计",
            user_id=4,
            organization_id=1,
        )
    assert stem == "从记忆走向理解"


def test_fallback_title_follows_output_language() -> None:
    """Overseas Traditional and English accounts never get a Simplified filename."""
    assert _fallback_title("plain", "zh") == "研讨文档"
    assert _fallback_title("teaching", "zh-hant") == "教學設計"
    assert _fallback_title("plain", "en") == "Seminar document"


@pytest.mark.asyncio
async def test_teaching_reply_archives_markdown_body() -> None:
    """A teaching-instruction reply becomes Word from the markdown, not a form."""
    source = "## 基本信息\n《呼吸作用》教学设计\n本节围绕细胞呼吸展开。\n<!-- mg-reply-kind:teaching_instruction -->"
    with patch("services.mindmate.reply_docx.llm_service.chat", AsyncMock()) as chat:
        payload, filename = await build_archived_reply_docx(
            source,
            user_prompt="帮我写这份教学设计",
            user_id=4,
            organization_id=1,
        )
    document = Document(io.BytesIO(payload))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert filename == "呼吸作用教学设计.docx"
    assert "细胞呼吸" in text
    assert "mg-reply-kind" not in text
    chat.assert_not_called()


@pytest.mark.asyncio
async def test_archived_reply_drops_thinking_and_html_comments() -> None:
    """Archived Word files keep the visible reply, not hidden model markup."""
    source = (
        "<think>内部推理</think>\n"
        "<!-- leftover comment -->\n"
        "## 基本信息\n《呼吸作用》教学设计\n本节围绕细胞呼吸展开。\n"
        "<!-- mg-reply-kind:teaching_instruction -->"
    )
    with patch("services.mindmate.reply_docx.llm_service.chat", AsyncMock()):
        payload, filename = await build_archived_reply_docx(
            source,
            user_prompt="帮我写这份教学设计",
            user_id=4,
            organization_id=1,
        )
    document = Document(io.BytesIO(payload))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert filename == "呼吸作用教学设计.docx"
    assert "细胞呼吸" in text
    assert "内部推理" not in text
    assert "leftover comment" not in text
