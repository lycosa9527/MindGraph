"""Clipped page images become library diagrams through the canvas vision reader."""

from __future__ import annotations

from collections.abc import Generator
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api.extension_diagram_import import router
from services.diagram.generation_library_save import SAVE_LIMIT_REACHED
from services.knowledge.extension_diagram_import import (
    CapturedDiagramImportError,
    CapturedDiagramRequest,
    import_captured_diagram,
    normalize_capture_image_mime,
)
from services.knowledge.vision_diagram import VisionDiagramResult
from utils.auth import get_current_user

app = FastAPI()
app.include_router(router, prefix="/api")

_JPEG = b"\xff\xd8\xff" + b"x" * 32


def _user() -> SimpleNamespace:
    """Signed-in teacher. Students are gated before this route's vision call."""
    user = SimpleNamespace()
    user.id = 42
    user.role = "teacher"
    user.organization_id = 7
    return user


def _request() -> CapturedDiagramRequest:
    """One clipped JPEG."""
    return CapturedDiagramRequest(
        user_id=42,
        organization_id=7,
        image_bytes=_JPEG,
        mime_type="image/jpeg",
        language="zh",
        page_title="笔记",
        page_url="https://www.xiaohongshu.com/explore/1",
        http_request_id="req-1",
    )


def _mindmap() -> VisionDiagramResult:
    """A recognized mind map, the same shape the canvas import keeps."""
    return VisionDiagramResult(
        recognized=True,
        diagram_type="mindmap",
        confidence=0.91,
        reason="radial map",
        spec={"topic": "睡眠", "children": [{"text": "作息"}]},
        topic="睡眠",
        raw_text="{}",
    )


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """Route client with the extension router mounted."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Generator[None, None, None]:
    """Reset FastAPI dependency overrides around each test."""
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_normalize_capture_image_mime_accepts_jpeg_png_and_webp() -> None:
    """Uploads use the content type, then the filename."""
    assert normalize_capture_image_mime("image/jpg", "a.bin") == "image/jpeg"
    assert normalize_capture_image_mime("", "clip.webp") == "image/webp"
    assert normalize_capture_image_mime("text/plain", "notes.txt") == ""


@pytest.mark.asyncio
async def test_import_saves_a_recognized_diagram() -> None:
    """A recognized picture is stored as a new library diagram."""
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            return_value=_mindmap(),
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
            return_value="diag-1",
        ) as save_mock,
        patch("services.knowledge.extension_diagram_import.schedule_module_activity") as activity,
    ):
        result = await import_captured_diagram(_request())
    assert result["diagram_id"] == "diag-1"
    assert result["diagram_type"] == "mind_map"
    assert result["topic"] == "睡眠"
    assert save_mock.await_args is not None
    assert save_mock.await_args.kwargs["diagram_type"] == "mind_map"
    assert save_mock.await_args.kwargs["spec"]["topic"] == "睡眠"
    activity.assert_called_once()


def _clip_text() -> VisionDiagramResult:
    """A newspaper clipping: the vision reader does not see a diagram."""
    return VisionDiagramResult(
        recognized=False,
        diagram_type="",
        confidence=0.2,
        reason="printed article",
        spec=None,
        topic="",
        raw_text="{}",
    )


@pytest.mark.asyncio
async def test_import_reads_a_clipping_when_it_is_not_a_diagram() -> None:
    """A picture without a diagram is OCR'd and saved as a generated mind map."""
    agent = AsyncMock()
    agent.generate_from_page_content = AsyncMock(
        return_value={
            "success": True,
            "spec": {"topic": "晨报", "children": [{"text": "天气"}]},
        }
    )
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            return_value=_clip_text(),
        ),
        patch(
            "services.knowledge.extension_diagram_import._read_clip_text",
            return_value="晨报\n今日天气转凉。",
        ),
        patch(
            "services.knowledge.extension_diagram_import.WebContentMindMapAgent",
            return_value=agent,
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
            return_value="diag-clip",
        ) as save_mock,
        patch("services.knowledge.extension_diagram_import.schedule_module_activity"),
    ):
        result = await import_captured_diagram(_request())
    assert result["diagram_id"] == "diag-clip"
    assert result["source"] == "ocr"
    assert result["topic"] == "晨报"
    assert save_mock.await_args is not None
    assert save_mock.await_args.kwargs["diagram_type"] == "mind_map"
    assert save_mock.await_args.kwargs["spec"]["topic"] == "晨报"
    sent = agent.generate_from_page_content.await_args
    assert sent is not None
    assert sent.kwargs["source_kind"] == "document"
    assert "今日天气" in sent.kwargs["page_content"]


@pytest.mark.asyncio
async def test_import_reads_text_when_diagram_recognition_fails() -> None:
    """A vision transport error still OCRs the clipping."""
    agent = AsyncMock()
    agent.generate_from_page_content = AsyncMock(
        return_value={"success": True, "spec": {"topic": "剪报", "children": [{"text": "标题"}]}}
    )
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            side_effect=KeyError("choices"),
        ),
        patch(
            "services.knowledge.extension_diagram_import._read_clip_text",
            return_value="剪报标题",
        ),
        patch(
            "services.knowledge.extension_diagram_import.WebContentMindMapAgent",
            return_value=agent,
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
            return_value="diag-fallback",
        ),
        patch("services.knowledge.extension_diagram_import.schedule_module_activity"),
    ):
        result = await import_captured_diagram(_request())
    assert result["diagram_id"] == "diag-fallback"
    assert result["source"] == "ocr"


@pytest.mark.asyncio
async def test_import_stops_when_the_vision_key_is_missing() -> None:
    """A missing vision key is not reported as an empty clipping."""
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            side_effect=ValueError("401 Unauthorized"),
        ),
        patch(
            "services.knowledge.extension_diagram_import._read_clip_text",
        ) as ocr_mock,
    ):
        with pytest.raises(CapturedDiagramImportError) as caught:
            await import_captured_diagram(_request())
    assert caught.value.code == "vision_unauthorized"
    ocr_mock.assert_not_called()


@pytest.mark.asyncio
async def test_import_rejects_a_picture_with_no_text() -> None:
    """A picture with no diagram and no readable words does not create a library row."""
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            return_value=_clip_text(),
        ),
        patch(
            "services.knowledge.extension_diagram_import._read_clip_text",
            return_value="",
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
        ) as save_mock,
    ):
        with pytest.raises(CapturedDiagramImportError) as caught:
            await import_captured_diagram(_request())
    assert caught.value.code == "not_a_diagram"
    save_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_import_rejects_ocr_text_over_the_model_cap() -> None:
    """OCR text over the Document Summary cap is rejected, not clipped."""
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            return_value=_clip_text(),
        ),
        patch(
            "services.knowledge.extension_diagram_import._read_clip_text",
            return_value="字" * 900_010,
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
        ) as save_mock,
    ):
        with pytest.raises(CapturedDiagramImportError) as caught:
            await import_captured_diagram(_request())
    assert caught.value.code == "content_too_long"
    save_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_import_reports_a_full_library() -> None:
    """A full library is a distinct failure from a vision miss."""
    with (
        patch(
            "services.knowledge.extension_diagram_import.detect_and_rebuild_diagram_from_image",
            new_callable=AsyncMock,
            return_value=_mindmap(),
        ),
        patch(
            "services.knowledge.extension_diagram_import.try_save_diagram_to_library",
            new_callable=AsyncMock,
            return_value=SAVE_LIMIT_REACHED,
        ),
        patch("services.knowledge.extension_diagram_import.schedule_module_activity"),
    ):
        with pytest.raises(CapturedDiagramImportError) as caught:
            await import_captured_diagram(_request())
    assert caught.value.code == "library_full"


def _override_user_and_db() -> None:
    """Skip auth and the database for the route tests."""
    app.dependency_overrides[get_current_user] = _user

    async def _db_override():
        db = MagicMock()
        db.in_transaction.return_value = False
        yield db

    app.dependency_overrides[get_async_db] = _db_override


def test_route_returns_the_new_diagram_id(client: TestClient) -> None:
    """The extension endpoint returns the library id for the clipped image."""
    _override_user_and_db()
    with (
        patch(
            "routers.api.extension_diagram_import.check_endpoint_rate_limit",
            new_callable=AsyncMock,
        ),
        patch(
            "routers.api.extension_diagram_import.import_captured_diagram",
            new_callable=AsyncMock,
            return_value={
                "success": True,
                "diagram_id": "diag-9",
                "diagram_type": "bubble_map",
                "topic": "习惯",
                "title": "习惯",
            },
        ),
    ):
        response = client.post(
            "/api/extension/import_captured_diagram",
            files={"file": ("clip.jpg", _JPEG, "image/jpeg")},
            data={"language": "zh", "page_title": "笔记"},
        )
    assert response.status_code == 200
    assert response.json()["diagram_id"] == "diag-9"


def test_route_maps_not_a_diagram_to_422(client: TestClient) -> None:
    """A picture that is not a diagram is a client error the popup can translate."""
    _override_user_and_db()
    with (
        patch(
            "routers.api.extension_diagram_import.check_endpoint_rate_limit",
            new_callable=AsyncMock,
        ),
        patch(
            "routers.api.extension_diagram_import.import_captured_diagram",
            new_callable=AsyncMock,
            side_effect=CapturedDiagramImportError("not_a_diagram"),
        ),
    ):
        response = client.post(
            "/api/extension/import_captured_diagram",
            files={"file": ("clip.jpg", _JPEG, "image/jpeg")},
            data={"language": "en"},
        )
    assert response.status_code == 422
    assert response.json()["detail"] == "not_a_diagram"


def test_route_maps_content_too_long_to_413(client: TestClient) -> None:
    """OCR text over the model cap is a payload-too-large error."""
    _override_user_and_db()
    with (
        patch(
            "routers.api.extension_diagram_import.check_endpoint_rate_limit",
            new_callable=AsyncMock,
        ),
        patch(
            "routers.api.extension_diagram_import.import_captured_diagram",
            new_callable=AsyncMock,
            side_effect=CapturedDiagramImportError("content_too_long"),
        ),
    ):
        response = client.post(
            "/api/extension/import_captured_diagram",
            files={"file": ("clip.jpg", _JPEG, "image/jpeg")},
            data={"language": "en"},
        )
    assert response.status_code == 413
    assert response.json()["detail"] == "content_too_long"


def test_route_rejects_a_non_image(client: TestClient) -> None:
    """Text uploads never reach the vision reader."""
    _override_user_and_db()
    with patch(
        "routers.api.extension_diagram_import.check_endpoint_rate_limit",
        new_callable=AsyncMock,
    ):
        response = client.post(
            "/api/extension/import_captured_diagram",
            files={"file": ("notes.txt", b"hello", "text/plain")},
            data={"language": "zh"},
        )
    assert response.status_code == 400
    assert response.json()["detail"] == "unsupported_image"
