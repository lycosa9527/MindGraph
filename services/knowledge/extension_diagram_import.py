"""Save a clipped page image as a library diagram.

A thinking map or mind map keeps the structure the vision reader rebuilt.
Any other picture is read as text and turned into a mind map, the same way
a newspaper clipping would be.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from agents.mind_maps.web_content_mind_map_agent import WebContentMindMapAgent
from services.diagram.generation_library_save import SAVE_LIMIT_REACHED, try_save_diagram_to_library
from services.features.media_usage import track_knowledge_media_usage
from services.knowledge.doc_summary_limits import content_exceeds_model_input
from services.knowledge.document_ocr import OCR_PROMPT, ocr_image_file
from services.knowledge.vision_diagram import detect_and_rebuild_diagram_from_image
from services.knowledge.vision_mindmap import VISION_MINDMAP_CALL_ERRORS
from services.llm.channel_media import channel_vision_text
from services.monitoring.module_activity import schedule_module_activity

logger = logging.getLogger(__name__)

MAX_CAPTURE_IMAGE_BYTES = 10 * 1024 * 1024

_ALLOWED_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
_SUFFIX_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
# Library rows from web capture use the same slug as generated mind maps.
_LIBRARY_DIAGRAM_TYPE = {"mindmap": "mind_map"}


class CapturedDiagramImportError(Exception):
    """A clipped image could not become a library diagram."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CapturedDiagramRequest:
    """One clipped image plus the signed-in user it should be saved for."""

    user_id: int
    organization_id: Optional[int]
    image_bytes: bytes
    mime_type: str
    language: str
    page_title: str
    page_url: str
    http_request_id: Optional[str]


def normalize_capture_image_mime(content_type: str, filename: str) -> str:
    """Return a supported image mime, or empty when the upload is not one."""
    raw_type = (content_type or "").split(";", 1)[0].strip().lower()
    if raw_type == "image/jpg":
        raw_type = "image/jpeg"
    if raw_type in _ALLOWED_IMAGE_TYPES:
        return raw_type
    suffix = ""
    dot = (filename or "").rfind(".")
    if dot >= 0:
        suffix = filename[dot:].lower()
    return _SUFFIX_TO_MIME.get(suffix, "")


def _library_diagram_type(diagram_type: str) -> str:
    """Map the vision slug onto the slug stored in the library."""
    return _LIBRARY_DIAGRAM_TYPE.get(diagram_type, diagram_type)


def _read_clip_text(image_bytes: bytes, mime_type: str) -> str:
    """OCR a clipped picture. Empty when neither reader finds words."""
    resolved_mime = mime_type if mime_type in _ALLOWED_IMAGE_TYPES else "image/jpeg"
    channel_text = asyncio.run(
        channel_vision_text(
            system="",
            user_text=OCR_PROMPT,
            image_bytes=image_bytes,
            mime_type=resolved_mime,
            media_kind="ocr",
        )
    )
    if channel_text is not None:
        return channel_text.strip()
    extension = {"image/png": ".png", "image/webp": ".webp"}.get(resolved_mime, ".jpg")
    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as handle:
            handle.write(image_bytes)
            temp_path = Path(handle.name)
        return ocr_image_file(str(temp_path), resolved_mime).strip()
    except (OSError, ValueError) as exc:
        logger.info("[ExtensionCapture] clip has no readable text: %s", exc)
        return ""
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)


def _vision_failure_code(exc: Exception) -> str:
    """Separate a missing DashScope key from a transient vision failure."""
    text = str(exc)
    if "401" in text or "Unauthorized" in text or "API key" in text:
        return "vision_unauthorized"
    return "vision_failed"


async def import_captured_diagram(request: CapturedDiagramRequest) -> dict[str, object]:
    """Recognize the clipped picture and save it as a new library diagram."""
    async with track_knowledge_media_usage(
        user_id=request.user_id,
        organization_id=request.organization_id,
        endpoint_path="/api/extension/import_captured_diagram",
    ):
        return await _import_captured_diagram_body(request)


async def _import_captured_diagram_body(request: CapturedDiagramRequest) -> dict[str, object]:
    """Recognize the clipped picture and save it as a new library diagram."""
    if not request.image_bytes:
        raise CapturedDiagramImportError("empty_image")
    if request.mime_type not in _ALLOWED_IMAGE_TYPES:
        raise CapturedDiagramImportError("unsupported_image")

    language = (request.language or "zh").strip()[:16] or "zh"
    vision = None
    try:
        vision = await detect_and_rebuild_diagram_from_image(
            request.image_bytes,
            mime_type=request.mime_type,
            language=language,
        )
    except ValueError as exc:
        if _vision_failure_code(exc) == "vision_unauthorized":
            logger.warning(
                "[ExtensionCapture] vision config failed user=%s: %s",
                request.user_id,
                exc,
            )
            raise CapturedDiagramImportError("vision_unauthorized") from exc
        logger.warning(
            "[ExtensionCapture] vision config failed user=%s, reading the clip as text: %s",
            request.user_id,
            exc,
        )
    except VISION_MINDMAP_CALL_ERRORS as exc:
        logger.warning(
            "[ExtensionCapture] vision failed user=%s, reading the clip as text: %s",
            request.user_id,
            exc,
        )

    if vision is not None and vision.recognized and vision.spec is not None and vision.diagram_type:
        title = (vision.topic or request.page_title or "Diagram").strip()[:200] or "Diagram"
        return await _save_captured_diagram(
            request,
            title=title,
            diagram_type=_library_diagram_type(vision.diagram_type),
            spec=vision.spec,
            language=language,
            topic=vision.topic or title,
            source="diagram",
        )

    if vision is not None:
        logger.info(
            "[ExtensionCapture] reading clip as text user=%s confidence=%s reason=%s",
            request.user_id,
            vision.confidence,
            vision.reason,
        )
    return await _import_clip_as_text(request, language)


async def _import_clip_as_text(request: CapturedDiagramRequest, language: str) -> dict[str, object]:
    """OCR a picture that is not a diagram, then build a mind map from the words."""
    text = (await asyncio.to_thread(_read_clip_text, request.image_bytes, request.mime_type)).strip()
    if not text:
        raise CapturedDiagramImportError("not_a_diagram")
    if content_exceeds_model_input(len(text)):
        raise CapturedDiagramImportError("content_too_long")

    agent = WebContentMindMapAgent()
    result = await agent.generate_from_page_content(
        page_content=text,
        language=language,
        content_format="text/plain",
        page_title=request.page_title or None,
        page_url=request.page_url or None,
        user_id=request.user_id,
        organization_id=request.organization_id,
        request_type="diagram_generation",
        endpoint_path="/api/extension/import_captured_diagram",
        http_request_id=request.http_request_id,
        source_kind="document",
    )
    raw_spec = result.get("spec") if isinstance(result, dict) else None
    if not isinstance(result, dict) or result.get("success") is not True or not isinstance(raw_spec, dict):
        logger.warning(
            "[ExtensionCapture] text mind map failed user=%s",
            request.user_id,
        )
        raise CapturedDiagramImportError("vision_failed")

    spec: dict[str, Any] = raw_spec
    raw_topic = spec.get("topic")
    topic = raw_topic if isinstance(raw_topic, str) else ""
    heading = " ".join(text.split())[:40]
    title = (topic or request.page_title or heading or "Picture").strip()[:200] or "Picture"
    return await _save_captured_diagram(
        request,
        title=title,
        diagram_type="mind_map",
        spec=spec,
        language=language,
        topic=topic or title,
        source="ocr",
    )


async def _save_captured_diagram(
    request: CapturedDiagramRequest,
    *,
    title: str,
    diagram_type: str,
    spec: dict[str, Any],
    language: str,
    topic: str,
    source: str,
) -> dict[str, object]:
    """Store one rebuilt or generated diagram and record the activity."""
    diagram_id = await try_save_diagram_to_library(
        request.user_id,
        title=title,
        diagram_type=diagram_type,
        spec=spec,
        language=language,
        organization_id=request.organization_id,
        http_request_id=request.http_request_id,
        log_prefix="extension_capture",
        source_channel="mindgraph",
    )
    if diagram_id == SAVE_LIMIT_REACHED:
        raise CapturedDiagramImportError("library_full")
    if not diagram_id:
        raise CapturedDiagramImportError("save_failed")

    schedule_module_activity(
        user_id=request.user_id,
        organization_id=request.organization_id,
        module="canvas",
        redis_activity_type="diagram_generation",
        details={"endpoint": "extension_import_captured_diagram", "diagram_type": diagram_type},
        detail=f"extension_capture {source} {title}",
        usage_source="mindgraph",
        usage_action="diagram_generate",
        title=title,
        prompt_preview=title,
        diagram_type=diagram_type,
        diagram_id=diagram_id,
    )
    return {
        "success": True,
        "diagram_id": diagram_id,
        "diagram_type": diagram_type,
        "topic": topic,
        "title": title,
        "source": source,
    }
