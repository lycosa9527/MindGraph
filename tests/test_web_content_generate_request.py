"""Validation tests for web-content mind map generate requests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from models.requests.requests_diagram import WebContentGenerateRequest, WebContentMindmapPngRequest
from prompts.mind_map_audience import build_mind_map_audience_instructions
from services.knowledge.doc_summary_limits import DOC_SUMMARY_MAX_INPUT_CHARS


def test_page_extract_accepts_text_above_the_old_32k_cap() -> None:
    """A long page is kept. The old web extract stopped at 32,000 characters."""
    page = "段" * 40_000
    web = WebContentGenerateRequest(page_content=page, language="zh")
    assert len(web.page_content) == 40_000


def test_page_extract_rejects_text_over_the_model_input_cap() -> None:
    """Extracted text still stops at the model input ceiling."""
    page = "段" * (DOC_SUMMARY_MAX_INPUT_CHARS + 1)
    with pytest.raises(ValidationError):
        WebContentGenerateRequest(page_content=page, language="zh")


def test_web_content_generate_rejects_unknown_language() -> None:
    """Reject unknown prompt output language codes."""
    with pytest.raises(ValidationError):
        WebContentGenerateRequest(page_content="text", language="not-a-locale")


def test_web_content_defaults_to_general_audience_level() -> None:
    """Omitted 专业程度 stays the canvas default."""
    web = WebContentGenerateRequest(page_content="text", language="zh")
    png = WebContentMindmapPngRequest(
        page_content="text",
        language="zh",
        width=1200,
        height=800,
        source_kind="web",
    )
    assert web.ai_content_level == "general"
    assert png.ai_content_level == "general"
    assert build_mind_map_audience_instructions(web.ai_content_level, "zh") is None


def test_web_content_accepts_canvas_audience_levels() -> None:
    """PNG and web generate accept the same 专业程度 ids as canvas."""
    req = WebContentMindmapPngRequest(
        page_content="text",
        language="zh",
        ai_content_level="Primary",
        width=1200,
        height=800,
        source_kind="web",
    )
    assert req.ai_content_level == "primary"
    block = build_mind_map_audience_instructions(req.ai_content_level, "zh")
    assert block is not None
    assert block.startswith("请按「小学」专业程度生成内容。")


def test_web_content_rejects_unknown_audience_level() -> None:
    """Unknown 专业程度 ids are rejected."""
    with pytest.raises(ValidationError):
        WebContentMindmapPngRequest(
            page_content="text",
            language="zh",
            ai_content_level="toddler",
            width=1200,
            height=800,
            source_kind="web",
        )
