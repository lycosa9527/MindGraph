"""Course cover stills from Wan image.

Wan 3.0 only generates video. Covers use ``wan2.7-image-pro``, the still
model already used for 16:9 plates in this repo.
"""

from __future__ import annotations

from services.infrastructure.http.error_handler import LLMProviderError
from services.t2i.wan_image_client import (
    download_image_bytes,
    poll_wan_image_task,
    submit_wan_image_task,
)

COVER_IMAGE_MODEL = "wan2.7-image-pro"
# Course cards are ~14rem wide at 16:10. 1024*640 is the smallest Wan still
# that keeps that shape (total pixels must stay at or above 768*768).
COVER_IMAGE_SIZE = "1024*640"
_POLL_SECONDS = 120.0
_DESCRIPTION_LIMIT = 800


def cover_prompt(title: str, description: str) -> str:
    """Prompt for a 16:10 course cover from the title and description."""
    name = title.strip()
    summary = description.strip()[:_DESCRIPTION_LIMIT]
    lines = [
        "一张横向 16:10 的课程封面，教育培训场景，现代、干净、浅石色背景。",
        f"课程标题：{name}",
    ]
    if summary:
        lines.append(f"课程简介：{summary}")
    lines.append("画面体现主题，可以有简短标题文字。不要水印，不要界面截图，不要二维码。")
    return "\n".join(lines)


async def generate_course_cover_png(title: str, description: str) -> bytes:
    """One Wan still, downloaded as PNG bytes."""
    task_id = await submit_wan_image_task(
        prompt=cover_prompt(title, description),
        model=COVER_IMAGE_MODEL,
        n=1,
        size=COVER_IMAGE_SIZE,
        watermark=False,
        enable_sequential=False,
        log_context="course-cover",
    )
    result = await poll_wan_image_task(
        task_id,
        timeout_seconds=_POLL_SECONDS,
        log_context="course-cover",
    )
    if not result.image_urls:
        raise LLMProviderError("Wan cover returned no image")
    return await download_image_bytes(result.image_urls[0])
