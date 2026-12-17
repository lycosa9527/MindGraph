"""
Cover images for a training-center course.

Accept a single JPEG, PNG, or WebP of at most 2 MB. Only re-encoded pixels
are published, under a content-specific key, before the catalog switches over.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
from io import BytesIO

from PIL import Image, ImageOps

from services.features.training_center.course_storage import course_prefix
from services.features.training_center.errors import TrainingCenterError

MAX_COVER_BYTES = 2 * 1024 * 1024
_MAX_PIXELS = 12_000_000
_FORMATS = ("JPEG", "PNG", "WEBP")


def prepare_cover(raw: bytes) -> bytes:
    """Bound decoding, orient once, then discard metadata and any non-image bytes."""
    if not raw or len(raw) > MAX_COVER_BYTES:
        raise TrainingCenterError("bad_cover")
    try:
        with Image.open(BytesIO(raw), formats=_FORMATS) as image:
            if image.width * image.height > _MAX_PIXELS or getattr(image, "is_animated", False):
                raise TrainingCenterError("bad_cover")
            image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, format="WEBP", quality=88)
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError, OverflowError) as exc:
        raise TrainingCenterError("bad_cover") from exc
    if output.tell() > MAX_COVER_BYTES:
        raise TrainingCenterError("bad_cover")
    return output.getvalue()


def cover_object_key(course_id: str, content: bytes) -> str:
    """Never replace the currently published cover during an independent upload."""
    digest = hashlib.sha256(content).hexdigest()[:32]
    return f"{course_prefix(course_id)}covers/{digest}.webp"


def cover_type(raw: bytes) -> str:
    """Verify the stored format on reads, including legacy unversioned covers."""
    if not raw or len(raw) > MAX_COVER_BYTES:
        raise TrainingCenterError("not_found")
    try:
        with Image.open(BytesIO(raw), formats=_FORMATS) as image:
            if image.width * image.height > _MAX_PIXELS:
                raise TrainingCenterError("not_found")
            content_type = f"image/{str(image.format).lower()}"
            image.verify()
            return content_type
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError, OverflowError) as exc:
        raise TrainingCenterError("not_found") from exc
