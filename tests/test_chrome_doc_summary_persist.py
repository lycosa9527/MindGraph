"""Chrome / web PNG path binds extract to Document Summary COS session."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from routers.api import web_content_generation as mod
from tests.typing_helpers import mock_await_kwargs


@pytest.mark.asyncio
async def test_persist_doc_summary_web_extract_binds_session_and_ingests() -> None:
    """Saved diagram gets a doc_summary package + web ingest (COS path)."""
    package = MagicMock()
    package.id = 42
    ensure = AsyncMock(return_value=package)
    ingest_text = AsyncMock()

    fake_db = MagicMock()
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_db)
    fake_cm.__aexit__ = AsyncMock(return_value=False)

    with (
        patch.object(mod, "user_rls_session", return_value=fake_cm),
        patch.object(mod, "KnowledgePackageService") as pkg_cls,
        patch.object(mod, "DocSummaryIngestService") as ingest_cls,
    ):
        pkg_cls.return_value.ensure_doc_summary_session = ensure
        ingest_cls.return_value.ingest_text = ingest_text

        await mod.persist_doc_summary_web_extract_for_diagram(
            user_id=7,
            diagram_id="diag-1",
            page_content="# Hello web",
            page_title="Example Page",
            page_url="https://example.com/a",
            language="en",
            http_request_id="req-1",
        )

    ensure.assert_awaited_once_with(
        diagram_id="diag-1",
        diagram_title="Example Page",
        create_if_missing=True,
    )
    ingest_text.assert_awaited_once()
    kwargs = mock_await_kwargs(ingest_text)
    assert kwargs["package_id"] == 42
    assert kwargs["content"] == "# Hello web"
    assert kwargs["source_kind"] == "web"
    assert kwargs["page_url"] == "https://example.com/a"


@pytest.mark.asyncio
async def test_persist_doc_summary_web_extract_skips_empty() -> None:
    """Empty capture does not create a Document Summary session."""
    with (
        patch.object(mod, "user_rls_session") as session_cls,
        patch.object(mod, "KnowledgePackageService") as pkg_cls,
    ):
        await mod.persist_doc_summary_web_extract_for_diagram(
            user_id=7,
            diagram_id="diag-1",
            page_content="   ",
            page_title="Empty",
            page_url=None,
            language=None,
            http_request_id=None,
        )

    session_cls.assert_not_called()
    pkg_cls.assert_not_called()


@pytest.mark.asyncio
async def test_persist_video_transcript_is_stored_as_a_document() -> None:
    """A video transcript uses the document source, the same shelf as 文档生成."""
    package = MagicMock()
    package.id = 9
    ingest_text = AsyncMock()
    fake_db = MagicMock()
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_db)
    fake_cm.__aexit__ = AsyncMock(return_value=False)

    with (
        patch.object(mod, "user_rls_session", return_value=fake_cm),
        patch.object(mod, "KnowledgePackageService") as pkg_cls,
        patch.object(mod, "DocSummaryIngestService") as ingest_cls,
    ):
        pkg_cls.return_value.ensure_doc_summary_session = AsyncMock(return_value=package)
        ingest_cls.return_value.ingest_text = ingest_text
        await mod.persist_doc_summary_web_extract_for_diagram(
            user_id=7,
            diagram_id="diag-video",
            page_content="# 睡眠课\n\n老师讲了睡眠。",
            page_title="睡眠课",
            page_url="https://www.bilibili.com/video/BV1xx",
            language="zh",
            http_request_id="req-video",
            source_kind="video",
        )
        named = mock_await_kwargs(ingest_text)
        ingest_text.reset_mock()
        await mod.persist_doc_summary_web_extract_for_diagram(
            user_id=7,
            diagram_id="diag-video",
            page_content="老师讲了睡眠。",
            page_title="  ",
            page_url=None,
            language="zh",
            http_request_id=None,
            source_kind="video",
        )

    assert named["source_kind"] == "video"
    assert named["title"] == "睡眠课"
    assert named["content"].startswith("# 睡眠课")
    untitled = mock_await_kwargs(ingest_text)
    assert untitled["title"] == "视频转写"
    assert untitled["source_kind"] == "video"


@pytest.mark.asyncio
async def test_persist_doc_summary_web_extract_swallows_failures() -> None:
    """Extract persistence must not raise into the PNG response path."""
    fake_db = MagicMock()
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_db)
    fake_cm.__aexit__ = AsyncMock(return_value=False)

    with (
        patch.object(mod, "user_rls_session", return_value=fake_cm),
        patch.object(mod, "KnowledgePackageService") as pkg_cls,
    ):
        pkg_cls.return_value.ensure_doc_summary_session = AsyncMock(side_effect=ValueError("busy"))
        await mod.persist_doc_summary_web_extract_for_diagram(
            user_id=7,
            diagram_id="diag-1",
            page_content="body",
            page_title="T",
            page_url=None,
            language=None,
            http_request_id="r",
        )
