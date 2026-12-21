"""Validation tests for web-content mind map generate requests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from models.requests.requests_diagram import WebContentGenerateRequest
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
