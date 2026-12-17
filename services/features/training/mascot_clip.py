"""Superadmin slide mascot: Wan 3.0 on a solid green screen, keyed to a transparent clip.

The stored file is the keyed animation. Dev writes it on local disk; production
writes the same key to the training COS bucket.
"""

from __future__ import annotations

import asyncio
import base64
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from PIL import Image

from scripts.desktop_pet.mascots import GREEN_SCREEN, NEGATIVE, clip_prompt, mascot_by_slug
from scripts.training_roles.env import dashscope_api_key
from scripts.training_roles.export import extract_keyed_frames, save_webp, scale_width
from scripts.training_roles.wan_client import (
    WAN3_VIDEO,
    WAN3_VIDEO_PRIME,
    download_mp4,
    poll_video_url,
    submit_video,
)
from services.features.training.courses.repository import add_asset, get_course
from services.features.training.storage.backend import put_bytes
from services.features.training.storage.keys import build_object_key, training_public_asset_url
from utils.db.session_open import system_rls_session

CLIP_MODEL = WAN3_VIDEO
CLIP_RESOLUTION = "720P"
CLIP_DURATION = 5
CLIP_RATIO = "9:16"
CLIP_WIDTH = 360
SCRIPT_LIMIT = 400

_JOBS: dict[str, dict[str, str]] = {}
_JOB_CAP = 24


def mascot_slugs() -> frozenset[str]:
    """Characters the slide clip may star."""
    return frozenset({"black", "white", "siamese", "raven", "schnauzer"})


def build_clip_prompt(slug: str, script: str) -> str:
    """Lock the character, then the pasted action, then a solid green screen."""
    if slug not in mascot_slugs():
        raise ValueError("unknown_mascot")
    action = " ".join(script.split())
    if not action:
        raise ValueError("empty_script")
    if len(action) > SCRIPT_LIMIT:
        raise ValueError("script_too_long")
    mascot = mascot_by_slug(slug)
    return f"{clip_prompt(mascot, action)}{GREEN_SCREEN}"


def _refuse_other_model() -> None:
    if CLIP_MODEL != WAN3_VIDEO or CLIP_MODEL == WAN3_VIDEO_PRIME:
        raise RuntimeError("mascot clip must use wan3.0-video")


def _ensure_ffmpeg() -> None:
    if shutil.which("ffmpeg"):
        return
    matches = sorted(Path(sys.prefix).glob("lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg-*"))
    if not matches:
        raise RuntimeError("ffmpeg not on PATH")
    link_dir = Path(tempfile.gettempdir()) / "mindgraph-ffmpeg"
    link_dir.mkdir(parents=True, exist_ok=True)
    link = link_dir / "ffmpeg"
    if not link.exists():
        link.symlink_to(matches[-1])
    os.environ["PATH"] = f"{link_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def _jpeg_data_url(still: Path, dest: Path) -> str:
    image = Image.open(still).convert("RGB")
    image.save(dest, format="JPEG", quality=90, optimize=True)
    payload = base64.b64encode(dest.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{payload}"


def _reference_media(slug: str, work: Path) -> list[dict[str, str]]:
    mascot = mascot_by_slug(slug)
    if not mascot["front"].is_file():
        raise RuntimeError("mascot still missing")
    refs = [{"type": "reference_image", "url": _jpeg_data_url(mascot["front"], work / "front.jpg")}]
    side = mascot["three_quarter"]
    if side.is_file():
        refs.append({"type": "reference_image", "url": _jpeg_data_url(side, work / "side.jpg")})
    return refs


def render_mascot_webp(slug: str, script: str) -> bytes:
    """Submit Wan 3.0, key the green, and return a looping transparent WebP."""
    _refuse_other_model()
    _ensure_ffmpeg()
    prompt = build_clip_prompt(slug, script)
    label = f"mascot-{slug}"
    with tempfile.TemporaryDirectory(prefix="mascot-clip-") as raw:
        work = Path(raw)
        task_id = submit_video(
            dashscope_api_key(),
            prompt,
            label,
            model=CLIP_MODEL,
            negative=NEGATIVE,
            media=_reference_media(slug, work),
            resolution=CLIP_RESOLUTION,
            duration=CLIP_DURATION,
            ratio=CLIP_RATIO,
            audio=False,
        )
        video_url = poll_video_url(dashscope_api_key(), task_id, label)
        mp4 = work / "take.mp4"
        download_mp4(video_url, mp4)
        frames = scale_width(extract_keyed_frames(mp4, work / "frames"), CLIP_WIDTH)
        if not frames:
            raise RuntimeError("mascot clip had no frames")
        dest = work / "mascot.webp"
        save_webp(frames, dest, lossless=False)
        return dest.read_bytes()


def open_clip_job(user_id: int, course_id: str) -> str:
    """Reserve a job row the browser can poll."""
    if len(_JOBS) >= _JOB_CAP:
        oldest = next(iter(_JOBS))
        _JOBS.pop(oldest, None)
    job_id = str(uuid.uuid4())
    _JOBS[job_id] = {"status": "running", "user_id": str(user_id), "course_id": course_id}
    return job_id


def clip_job(job_id: str, user_id: int) -> dict[str, str] | None:
    """The caller's job, or nothing."""
    row = _JOBS.get(job_id)
    if row is None or row.get("user_id") != str(user_id):
        return None
    return row


async def finish_clip_job(job_id: str, course_id: str, slug: str, script: str) -> None:
    """Render, store the transparent clip, and mark the job ready or failed."""
    row = _JOBS.get(job_id)
    if row is None:
        return
    try:
        data = await asyncio.to_thread(render_mascot_webp, slug, script)
        asset_id = str(uuid.uuid4())
        logical_key = build_object_key(course_id, "mascot", asset_id, ".webp")
        await put_bytes(logical_key, data, content_type="image/webp")
        async with system_rls_session() as db:
            course = await get_course(db, course_id)
            if course is None:
                raise RuntimeError("course missing")
            await add_asset(
                db,
                course,
                asset_id=asset_id,
                role="mascot",
                logical_key=logical_key,
                mime="image/webp",
                bytes_size=len(data),
            )
            await db.commit()
        row["status"] = "ready"
        row["asset_id"] = asset_id
        row["url"] = training_public_asset_url(logical_key)
    except (RuntimeError, TimeoutError, OSError, ValueError):
        row["status"] = "failed"
