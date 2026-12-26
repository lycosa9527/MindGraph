"""Unified Kitty / one-sentence conversation image processing.

Classify with vision (thinking off): hand-drawn mind map → rebuild canvas +
markdown outline extract; otherwise OCR → Document Summary extract.md.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from agents.mind_maps.mind_map_agent import MindMapAgent
from services.features.media_usage import track_knowledge_media_usage
from services.knowledge.doc_summary_ingest import DocSummaryIngestService
from services.knowledge.document_ocr import OCR_PROMPT
from services.knowledge.document_processor import DocumentProcessor
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.mindmap_outline_md import mindmap_spec_to_outline_markdown
from services.knowledge.vision_diagram import detect_and_rebuild_diagram_from_image
from services.knowledge.vision_mindmap import (
    VISION_MINDMAP_CALL_ERRORS,
    detect_and_rebuild_mindmap_from_image,
)
from services.knowledge.vision_mindmap_apply import apply_rebuilt_mindmap_to_library
from services.llm.channel_media import channel_vision_text
from services.utils.error_types import DATABASE_ERRORS, FILE_IO_ERRORS, REDIS_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

_PERSIST_ERRORS: tuple[type[BaseException], ...] = (
    ValueError,
    RuntimeError,
    *DATABASE_ERRORS,
    *REDIS_ERRORS,
    *FILE_IO_ERRORS,
)

OCR_EXCERPT_CHARS = 480


def _raise_vision_failure(vision_error: str) -> None:
    """Turn a vision call error into the message the canvas toast already matches."""
    if "401" in vision_error or "Unauthorized" in vision_error:
        raise ValueError("DashScope vision API unauthorized (check QWEN_API_KEY)")
    raise ValueError(f"Vision recognition failed: {vision_error[:240]}")


async def _review_canvas_diagram(
    *,
    image_bytes: bytes,
    mime_type: str,
    language: str,
) -> Dict[str, Any]:
    """Name the diagram and return its spec. The user confirms before the canvas loads."""
    vision_error: Optional[str] = None
    vision = None
    try:
        vision = await detect_and_rebuild_diagram_from_image(
            image_bytes,
            mime_type=mime_type,
            language=language,
        )
    except ValueError as exc:
        vision_error = str(exc).strip() or "Vision configuration error"
        logger.warning("[ConversationImage] diagram review config failed: %s", vision_error)
    except VISION_MINDMAP_CALL_ERRORS as exc:
        vision_error = str(exc).strip() or type(exc).__name__
        logger.warning("[ConversationImage] diagram review failed: %s", vision_error)

    if vision is not None and vision.recognized and vision.spec is not None:
        return {
            "success": True,
            "mode": "review",
            "is_mindmap": vision.diagram_type == "mindmap",
            "diagram_type": vision.diagram_type,
            "confidence": vision.confidence,
            "reason": vision.reason,
            "spec": vision.spec,
            "topic": vision.topic,
            "package_id": None,
            "doc_summary_saved": False,
            "library": {},
        }
    if vision_error:
        _raise_vision_failure(vision_error)
    raise ValueError("No hand-drawn mind map detected")


async def process_conversation_image(
    *,
    user_id: int,
    organization_id: Optional[int],
    image_bytes: bytes,
    mime_type: str,
    filename: str,
    language: str,
    diagram_id: str = "",
    diagram_title: Optional[str] = None,
    apply_to_library: bool = True,
    canvas_review: bool = False,
) -> Dict[str, Any]:
    """Classify image and optionally persist extract / rebuild a hand-drawn map."""
    async with track_knowledge_media_usage(
        user_id=user_id,
        organization_id=organization_id,
        endpoint_path="/api/kitty/conversation_image",
    ):
        return await _process_conversation_image_body(
            user_id=user_id,
            organization_id=organization_id,
            image_bytes=image_bytes,
            mime_type=mime_type,
            filename=filename,
            language=language,
            diagram_id=diagram_id,
            diagram_title=diagram_title,
            apply_to_library=apply_to_library,
            canvas_review=canvas_review,
        )


async def _process_conversation_image_body(
    *,
    user_id: int,
    organization_id: Optional[int],
    image_bytes: bytes,
    mime_type: str,
    filename: str,
    language: str,
    diagram_id: str = "",
    diagram_title: Optional[str] = None,
    apply_to_library: bool = True,
    canvas_review: bool = False,
) -> Dict[str, Any]:
    """Classify image and optionally persist extract / rebuild a hand-drawn map.

    When ``diagram_id`` is empty (canvas-only import), return a rebuilt mind-map
    ``spec`` without Document Summary or library writes. OCR fallback still
    requires a library ``diagram_id``.

    ``canvas_review`` names the diagram type and returns the spec for a manual
    confirm dialog. It does not write Document Summary or the library.

    Returns a JSON-serializable result with ``mode`` ``handdrawn`` | ``text`` | ``review``.
    """
    diagram_id = (diagram_id or "").strip()
    canvas_only = not diagram_id
    if not image_bytes:
        raise ValueError("Empty image")

    page_title = (filename or "Image").strip()[:200] or "Image"
    language = (language or "zh").strip() or "zh"
    if canvas_review:
        return await _review_canvas_diagram(
            image_bytes=image_bytes,
            mime_type=mime_type,
            language=language,
        )

    vision = None
    vision_error: Optional[str] = None
    try:
        vision = await detect_and_rebuild_mindmap_from_image(
            image_bytes,
            mime_type=mime_type,
            language=language,
        )
    except ValueError as exc:
        # Missing / invalid local config (e.g. empty QWEN_API_KEY).
        vision_error = str(exc).strip() or "Vision configuration error"
        logger.warning(
            "[ConversationImage] vision config failed user=%s: %s",
            user_id,
            vision_error,
        )
    except VISION_MINDMAP_CALL_ERRORS as exc:
        vision_error = str(exc).strip() or type(exc).__name__
        logger.warning(
            "[ConversationImage] vision detect failed user=%s: %s",
            user_id,
            vision_error,
        )

    if vision is not None and vision.is_mindmap and vision.spec is not None:
        agent = MindMapAgent(model="qwen")
        # Vision prompt allows any branch count; do not enforce generation 4–8 hierarchy.
        is_valid, validation_msg = agent.validate_output(
            vision.spec,
            enforce_hierarchy=False,
        )
        if is_valid:
            enhanced = await agent.enhance_spec(vision.spec)
            if isinstance(enhanced, dict) and enhanced.get("topic"):
                outline = mindmap_spec_to_outline_markdown(enhanced)
                topic = str(enhanced.get("topic") or "").strip()
                if canvas_only:
                    return {
                        "success": True,
                        "mode": "handdrawn",
                        "is_mindmap": True,
                        "confidence": vision.confidence,
                        "reason": vision.reason,
                        "spec": enhanced,
                        "diagram_type": agent.diagram_type,
                        "topic": topic,
                        "package_id": None,
                        "doc_summary_saved": False,
                        "library": {},
                        "outline_markdown": outline,
                        "reply_key": "handdrawn",
                    }
                package_id = await _persist_doc_summary_markdown(
                    user_id=user_id,
                    diagram_id=diagram_id,
                    diagram_title=diagram_title or page_title,
                    markdown=outline,
                    title=f"{page_title} (hand-drawn)",
                    language=language,
                    source_kind="handdrawn_mindmap",
                    extra_metadata={
                        "vision_source": "handdrawn",
                        "confidence": vision.confidence,
                    },
                )
                if package_id is None:
                    raise RuntimeError("Failed to save hand-drawn outline to Document Summary")
                library: Dict[str, Any] = {}
                if apply_to_library:
                    library = await apply_rebuilt_mindmap_to_library(
                        user_id=user_id,
                        diagram_id=diagram_id,
                        spec=enhanced,
                        language=language,
                        title=diagram_title or page_title,
                        organization_id=organization_id,
                    )
                return {
                    "success": True,
                    "mode": "handdrawn",
                    "is_mindmap": True,
                    "confidence": vision.confidence,
                    "reason": vision.reason,
                    "spec": enhanced,
                    "diagram_type": agent.diagram_type,
                    "topic": topic,
                    "package_id": package_id,
                    "doc_summary_saved": True,
                    "library": library,
                    "outline_markdown": outline,
                    "reply_key": "handdrawn",
                }
            logger.warning(
                "[ConversationImage] enhance_spec invalid user=%s",
                user_id,
            )
        else:
            logger.warning(
                "[ConversationImage] rebuilt spec invalid user=%s: %s",
                user_id,
                validation_msg,
            )

    if canvas_only:
        if vision_error:
            _raise_vision_failure(vision_error)
        raise ValueError("No hand-drawn mind map detected")

    ocr_text = await channel_vision_text(
        system="",
        user_text=OCR_PROMPT,
        image_bytes=image_bytes,
        mime_type=mime_type,
        user_id=user_id,
        organization_id=organization_id,
        media_kind="ocr",
    )
    if ocr_text is None:
        ocr_text = _ocr_image_bytes(image_bytes, mime_type=mime_type, filename=filename)
    else:
        ocr_text = ocr_text.strip()
    if not ocr_text:
        raise ValueError("No text extracted from image")

    package_id = await _persist_doc_summary_markdown(
        user_id=user_id,
        diagram_id=diagram_id,
        diagram_title=diagram_title or page_title,
        markdown=ocr_text,
        title=page_title,
        language=language,
        source_kind="image_ocr",
        extra_metadata={"vision_source": "ocr"},
    )
    if package_id is None:
        raise RuntimeError("Failed to save OCR extract to Document Summary")
    excerpt = ocr_text[:OCR_EXCERPT_CHARS].strip()
    if len(ocr_text) > OCR_EXCERPT_CHARS:
        excerpt = excerpt.rstrip() + "…"
    return {
        "success": True,
        "mode": "text",
        "is_mindmap": False,
        "confidence": vision.confidence if vision is not None else 0.0,
        "reason": vision.reason if vision is not None else "ocr",
        "package_id": package_id,
        "doc_summary_saved": True,
        "ocr_text": ocr_text,
        "ocr_excerpt": excerpt,
        "reply_key": "text",
    }


def _ocr_image_bytes(image_bytes: bytes, *, mime_type: str, filename: str) -> str:
    """OCR via DocumentProcessor temp file."""
    suffix = Path(filename or "upload.jpg").suffix or ".jpg"
    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(image_bytes)
            temp_path = Path(tmp.name)
        processor = DocumentProcessor()
        extracted = processor.extract_text(str(temp_path), mime_type)
        return (extracted or "").strip()
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)


async def _persist_doc_summary_markdown(
    *,
    user_id: int,
    diagram_id: str,
    diagram_title: str,
    markdown: str,
    title: str,
    language: str,
    source_kind: str,
    extra_metadata: Optional[dict] = None,
) -> Optional[int]:
    """Ensure Doc Summary session and store markdown extract."""
    try:
        async with user_rls_session(user_id) as db:
            packages = KnowledgePackageService(db, user_id)
            package = await packages.ensure_doc_summary_session(
                diagram_id=diagram_id,
                diagram_title=diagram_title,
                create_if_missing=True,
            )
            ingest = DocSummaryIngestService(db, user_id)
            await ingest.ingest_text(
                package_id=package.id,
                content=markdown,
                title=title,
                source_kind=source_kind,
                language=language,
                extra_metadata=extra_metadata,
            )
            return int(package.id)
    except _PERSIST_ERRORS as exc:
        logger.warning(
            "[ConversationImage] doc_summary persist failed user=%s diagram=%s: %s",
            user_id,
            diagram_id,
            exc,
        )
        return None
