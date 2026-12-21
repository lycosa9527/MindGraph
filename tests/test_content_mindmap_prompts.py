"""Tests for document vs web content mind-map prompt selection."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from agents.mind_maps.web_content_mind_map_agent import WebContentMindMapAgent
from prompts import get_prompt
from utils.prompt_locale import build_extracted_content_user_block


def test_document_and_web_prompts_are_registered() -> None:
    """Both source-kind prompts resolve for en/zh."""
    assert "Ignore site chrome" in get_prompt("mind_map", "en", "web_content_generation")
    document_en = get_prompt("mind_map", "en", "document_content_generation")
    document_zh = get_prompt("mind_map", "zh", "document_content_generation")
    assert "Cover the **whole** document" in document_en
    assert "Follow the source hierarchy" in document_en
    assert "Do not over-expand" in document_en
    assert "忽略网站导航" in get_prompt("mind_map", "zh", "web_content_generation")
    assert "覆盖**全文**" in document_zh
    assert "尽量按原文层级" in document_zh
    assert "不要过度发散" in document_zh
    assert "4, 6, or 8" not in document_en
    assert "invent MECE teaching branches" not in document_en
    assert "4、6 或 8" not in document_zh
    assert "MECE 教学分支" not in document_zh


def test_document_user_block_omits_url() -> None:
    """Document wrapper uses document title, not page URL."""
    block = build_extracted_content_user_block(
        page_content="Chapter 1\nHello",
        language="en",
        content_format="text/markdown",
        page_title="My Book",
        page_url="https://example.com",
        source_kind="document",
    )
    assert "Document title: My Book" in block
    assert "Page URL" not in block
    assert "Chapter 1" in block


def test_web_user_block_keeps_url() -> None:
    """Web wrapper still includes page URL."""
    block = build_extracted_content_user_block(
        page_content="Article body",
        language="en",
        content_format="text/plain",
        page_title="News",
        page_url="https://example.com/a",
        source_kind="web",
    )
    assert "Page URL: https://example.com/a" in block
    assert "Page title: News" in block


def _valid_spec() -> dict[str, object]:
    return {
        "topic": "Course",
        "children": [{"text": f"Section {idx}", "children": [{"text": f"Point {idx}"}]} for idx in range(4)],
    }


@pytest.mark.asyncio
async def test_document_generate_uses_qwen_flash_route() -> None:
    """Document Summary follows the Qwen generation route, not Express."""
    agent = WebContentMindMapAgent()
    chat = AsyncMock(return_value=_valid_spec())
    with (
        patch("agents.mind_maps.web_content_mind_map_agent.llm_service.chat", chat),
        patch.object(agent, "enhance_spec", AsyncMock(side_effect=lambda spec: spec)),
    ):
        result = await agent.generate_from_page_content(
            page_content="Chapter 1\nHello",
            language="en",
            source_kind="document",
        )
    assert result["success"] is True
    assert chat.await_args is not None
    assert chat.await_args.kwargs["model"] == "qwen"


@pytest.mark.asyncio
async def test_web_generate_stays_on_express() -> None:
    """Chrome / web content generation still uses Express."""
    agent = WebContentMindMapAgent()
    chat = AsyncMock(return_value=_valid_spec())
    with (
        patch("agents.mind_maps.web_content_mind_map_agent.llm_service.chat", chat),
        patch.object(agent, "enhance_spec", AsyncMock(side_effect=lambda spec: spec)),
    ):
        result = await agent.generate_from_page_content(
            page_content="Article body",
            language="en",
            source_kind="web",
        )
    assert result["success"] is True
    assert chat.await_args is not None
    assert chat.await_args.kwargs["model"] == "express"
