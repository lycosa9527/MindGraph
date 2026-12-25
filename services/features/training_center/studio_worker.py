"""Durable MindSchool jobs, claimed one at a time per processing slot."""

import asyncio
import logging
import os
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import TrainingCenterJob
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.studio_content import generate_captions, generate_quiz
from services.features.training_center.studio_media import prepare_media
from services.features.training_center.studio_review import read_captions, stage_captions, stage_quiz
from services.features.training_center.studio_upload import video_key
from services.utils.error_types import COS_SDK_ERRORS, DATABASE_ERRORS, LLM_CALL_FAILURES
from services.utils.tencent_cos_client import download_file
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
_RUNNING = ("media", "captions", "quiz")
_FAILURES = (*LLM_CALL_FAILURES, *COS_SDK_ERRORS, subprocess.SubprocessError, TrainingCenterError)


def _next_step(job: TrainingCenterJob) -> str:
    if not job.duration_ms:
        return "media"
    if not job.caption_digest:
        return "captions"
    return "quiz"


async def claim(db: AsyncSession) -> TrainingCenterJob | None:
    """SKIP LOCKED permits separate servers to work on different lessons without a broker."""
    expired = datetime.now(UTC) - timedelta(minutes=10)
    await db.execute(
        update(TrainingCenterJob)
        .where(TrainingCenterJob.state.in_(_RUNNING), TrainingCenterJob.updated_at < expired)
        .values(state="failed", error="interrupted", version=TrainingCenterJob.version + 1)
        .execution_options(synchronize_session=False)
    )
    job = await db.scalar(
        select(TrainingCenterJob)
        .where(TrainingCenterJob.state == "queued")
        .order_by(TrainingCenterJob.updated_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job:
        job.state = _next_step(job)
        job.version += 1
        await db.flush()
        db.expunge(job)
    await db.commit()
    return job


async def _checkpoint(job: TrainingCenterJob, state: str, error: str = "") -> None:
    """Fence late workers. No database session stays open while FFmpeg or ASR runs."""
    async with system_rls_session() as db:
        saved = await db.scalar(
            update(TrainingCenterJob)
            .where(TrainingCenterJob.id == job.id, TrainingCenterJob.version == job.version)
            .values(
                state=state,
                error=error,
                version=job.version + 1,
                duration_ms=job.duration_ms,
                thumbnail_key=job.thumbnail_key,
                caption_digest=job.caption_digest,
                quiz_digest=job.quiz_digest,
            )
            .returning(TrainingCenterJob.version)
        )
        if saved is None:
            raise TrainingCenterError("conflict")
        await db.commit()
        job.version = saved
        job.state = state


async def _heartbeat(job: TrainingCenterJob) -> None:
    while True:
        await asyncio.sleep(30)
        try:
            async with system_rls_session() as db:
                await db.execute(
                    update(TrainingCenterJob)
                    .where(TrainingCenterJob.id == job.id, TrainingCenterJob.version == job.version)
                    .values(updated_at=datetime.now(UTC))
                )
                await db.commit()
        except DATABASE_ERRORS:
            logger.warning("MindSchool heartbeat failed job=%s", job.id)


def _transcribe(job: TrainingCenterJob, source: Path) -> None:
    raw = generate_captions(source, video_key(job), job.duration_ms)
    stage_captions(job, raw)


def _questions(job: TrainingCenterJob) -> None:
    _, transcript = read_captions(job)
    stage_quiz(job, transcript, generate_quiz(job.id, transcript))


async def process_job(job: TrainingCenterJob) -> None:
    """Resume from the last successful step; preserve editable captions on model failure."""
    pulse = asyncio.create_task(_heartbeat(job))
    try:
        if job.state in {"media", "captions"}:
            with TemporaryDirectory(prefix="mindschool-") as directory:
                source = Path(directory) / "lesson.mp4"
                if not await asyncio.to_thread(download_file, video_key(job), source):
                    raise TrainingCenterError("download_failed")
                if source.stat().st_size != job.size:
                    raise TrainingCenterError("bad_video")
                if job.state == "media":
                    job.duration_ms, job.thumbnail_key = await asyncio.to_thread(prepare_media, source, video_key(job))
                    await _checkpoint(job, "captions")
                await asyncio.to_thread(_transcribe, job, source)
                await _checkpoint(job, "quiz")
        await asyncio.to_thread(_questions, job)
        await _checkpoint(job, "ready")
    except _FAILURES as exc:
        if isinstance(exc, TrainingCenterError) and exc.code == "conflict":
            return
        logger.warning("MindSchool job=%s stage=%s error=%s", job.id, job.state, type(exc).__name__)
        await _checkpoint(job, "failed", f"{job.state}_failed")
    finally:
        pulse.cancel()
        await asyncio.gather(pulse, return_exceptions=True)


async def _run() -> None:
    while True:
        try:
            async with system_rls_session() as db:
                job = await claim(db)
            if job:
                await process_job(job)
                continue
        except (*DATABASE_ERRORS, *_FAILURES) as exc:
            logger.warning("MindSchool worker unavailable: %s", type(exc).__name__)
        await asyncio.sleep(5)


@asynccontextmanager
async def studio_workers(main_worker: bool) -> AsyncIterator[None]:
    """Start bounded processing on authoring servers; zero disables it on read-only nodes."""
    configured = os.getenv("MINDSCHOOL_STUDIO_WORKERS", "2").strip()
    count = min(4, int(configured)) if main_worker and configured.isdecimal() else 0
    tasks = [asyncio.create_task(_run(), name=f"mindschool-{i}") for i in range(count)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
