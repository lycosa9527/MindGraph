"""Explicit, resumable clip analysis. The actor must first see the recording under lesson RLS."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx2
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.clip_lesson import ClipLesson, ClipLessonAnalysis
from models.domain.vod import VodMedia
from services.features.clip_lessons import analysis_providers as providers
from services.features.clip_lessons import storage
from services.features.clip_lessons.analysis_media import AudioRanges, staged_audio
from services.features.clip_lessons.catalog import org_lesson_id
from services.features.clip_lessons.errors import ClipLessonError
from services.features.media_usage import (
    assert_user_media_budget,
    audio_proxy_tokens,
    settle_media_usage,
)
from services.features.clip_lessons.lessons import check_source, get_visible_lesson, lock_lesson
from services.features.clip_lessons.sequence import load_slices
from services.features.vod.catalog import VodCatalogError
from services.features.vod.vod_api import TencentVodApiError
from services.knowledge.audio_transcription import TranscriptionFailed
from services.utils import tencent_cos_client as cos
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, LLM_CALL_FAILURES, SQLAlchemyError
from utils.db.rls_context import RlsContext, scoped_rls_context
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
_LEASE = timedelta(minutes=3)
_HEARTBEAT_SECONDS = 45
_ERRORS = (*LLM_CALL_FAILURES, httpx2.HTTPError, SQLAlchemyError, VodCatalogError, TencentVodApiError)


@dataclass(frozen=True, slots=True)
class AnalysisJob:
    """Immutable authorization snapshot; no session or playback credentials leave the request."""

    lesson_id: str
    organization_id: int
    user_id: int
    source_version: int
    finished_revision: int
    ranges: AudioRanges
    recording: str
    job_id: str
    video_key: str | None
    media_id: str | None
    file_id: str | None
    task_id: str | None
    cues: providers.Items
    activities: providers.Items

    @property
    def output_prefix(self) -> str:
        """Stable across worker leases, distinct for each recording and playback sequence."""
        digest = self.recording.split(":")[-1]
        return f"clip-teaching/outputs/{self.organization_id}/{self.lesson_id}/analysis/{digest}"


async def _ranges(db: AsyncSession, lesson_id: str) -> AudioRanges:
    """Collapse only contiguous cuts; preserve ordering, overlaps and replays."""
    runs: list[tuple[int, int | None]] = []
    for item in await load_slices(db, lesson_id):
        if runs and runs[-1][1] == item.start_ms:
            runs[-1] = (runs[-1][0], item.end_ms)
        else:
            runs.append((item.start_ms, item.end_ms))
    return tuple(runs)


def _recording(lesson: ClipLesson, ranges: AudioRanges) -> tuple[str, str | None]:
    """Separate old source-time caches and key new results by the audio actually requested."""
    owner: str | None = lesson.id
    # Only the deterministic organization mirrors of the published catalog share work.
    key = lesson.local_video_key
    if key and key.endswith("/video.mp4") and not storage.uses_local_disk():
        storage.video_media_type(key)
        if org_lesson_id(lesson.organization_id, key.split("/")[1]) == lesson.id:
            owner = None
    identity = json.dumps([owner, key, lesson.vod_media_id, lesson.source_version, ranges])
    return "sequence:" + hashlib.sha256(identity.encode()).hexdigest(), owner


async def _active(db: AsyncSession, row: ClipLessonAnalysis) -> bool:
    """A re-edit (including A → B → A) or removed mirror must not strand a live lease."""
    expires = row.lease_until if row.lease_until.tzinfo else row.lease_until.replace(tzinfo=UTC)
    if expires <= datetime.now(UTC) or row.claim_revision is None:
        return False
    return bool(
        await db.scalar(
            select(ClipLesson.id).where(
                ClipLesson.id == row.claim_lesson_id,
                ClipLesson.source_version == row.source_version,
                ClipLesson.finished_revision == row.claim_revision,
            )
        )
    )


async def _payload(db: AsyncSession, lesson: ClipLesson, row: ClipLessonAnalysis | None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "source_version": lesson.source_version,
        "revision": lesson.revision,
        "editing_finished": lesson.finished_revision is not None,
        "timebase": "sequence",
        "status": "idle",
        "cues": [],
        "activities": [],
    }
    if row is None or row.source_version != lesson.source_version:
        return payload
    status = row.status
    if status == "processing" and not await _active(db, row):
        # Polling is read-only. Only an explicit POST can reclaim abandoned work.
        status = "failed"
    # An unpublished Qwen result is a retry checkpoint, not a finished analysis.
    payload.update(status=status, cues=row.cues, activities=row.activities if status == "ready" else [])
    if status == "processing":
        # The persisted checkpoints also describe progress after a retry or page reload.
        payload["stage"] = "activities" if row.cues else "transcribing" if row.task_id else "extracting"
    return payload


async def read_analysis(db: AsyncSession, user: User, lesson_id: str) -> dict[str, Any]:
    """Read only the current recording, without resolving media or scheduling provider calls."""
    lesson = await get_visible_lesson(db, user, lesson_id)
    if lesson.finished_revision is None or not (lesson.local_video_key or lesson.vod_media_id):
        return await _payload(db, lesson, None)
    recording, _ = _recording(lesson, await _ranges(db, lesson.id))
    async with scoped_rls_context(db, RlsContext.system_bootstrap()):
        row = await db.get(ClipLessonAnalysis, recording, populate_existing=True)
        return await _payload(db, lesson, row)


async def _claim(
    db: AsyncSession, user: User, lesson: ClipLesson, ranges: AudioRanges
) -> tuple[dict[str, Any], AnalysisJob | None]:
    recording, owner = _recording(lesson, ranges)
    if lesson.finished_revision is None:
        lesson.finished_revision = lesson.revision
        await db.flush()
    # FOR UPDATE alone cannot serialize two first requests for a previously unseen recording.
    await db.scalar(select(func.pg_advisory_xact_lock(func.hashtextextended(f"clip-analysis:{recording}", 0))))
    row = await db.get(ClipLessonAnalysis, recording, with_for_update=True, populate_existing=True)
    current = await _payload(db, lesson, row)
    if current["status"] in ("processing", "ready"):
        return current, None
    if row is None:
        row = ClipLessonAnalysis(recording=recording, lesson_id=owner)
    if current["status"] == "idle":
        row.source_version = lesson.source_version
        row.cues, row.activities, row.task_id = [], [], None
    file_id = None
    if not (lesson.local_video_key or row.cues or row.task_id):
        file_id = await db.scalar(
            select(VodMedia.file_id).where(
                VodMedia.id == lesson.vod_media_id, VodMedia.organization_id == lesson.organization_id
            )
        )
        if not file_id:
            raise ClipLessonError("video_missing", 404)
    row.status = "processing"
    row.claim_lesson_id = lesson.id
    row.claim_revision = lesson.finished_revision
    row.job_id = str(uuid4())
    row.lease_until = datetime.now(UTC) + _LEASE
    db.add(row)
    await db.flush()
    job = AnalysisJob(
        lesson_id=lesson.id,
        organization_id=lesson.organization_id,
        user_id=user.id,
        source_version=lesson.source_version,
        finished_revision=lesson.finished_revision,
        ranges=ranges,
        recording=recording,
        job_id=row.job_id,
        video_key=lesson.local_video_key,
        media_id=lesson.vod_media_id,
        file_id=file_id,
        task_id=row.task_id,
        cues=row.cues,
        activities=row.activities,
    )
    return await _payload(db, lesson, row), job


async def start_analysis(
    db: AsyncSession, user: User, lesson_id: str, source_version: int, revision: int
) -> tuple[dict[str, Any], AnalysisJob | None]:
    """Authorize and pin the saved cut as the viewer before writing the system-owned claim."""
    lesson = await get_visible_lesson(db, user, lesson_id, writing=True)
    check_source(lesson, source_version)
    if lesson.revision != revision:
        raise ClipLessonError("revision_conflict", 409)
    if not (lesson.local_video_key or lesson.vod_media_id):
        raise ClipLessonError("video_missing", 409)
    ranges = await _ranges(db, lesson.id)
    if not ranges:
        raise ClipLessonError("sequence_empty", 409)
    org_id = getattr(user, "organization_id", None)
    scoped_org = int(org_id) if org_id is not None else None
    await assert_user_media_budget(int(user.id), scoped_org, "clip_lesson_asr")
    await assert_user_media_budget(int(user.id), scoped_org, "clip_lesson_analysis")
    async with scoped_rls_context(db, RlsContext.system_bootstrap()):
        result = await _claim(db, user, lesson, ranges)
    await db.commit()
    return result


class _Superseded(Exception):
    """The recording changed or a retry took ownership of an expired lease."""


async def _checkpoint(job: AnalysisJob, **changes: Any) -> None:
    """Fence each write and paid stage. Do not keep a transaction open during external work."""
    current_source = select(ClipLesson.id).where(
        ClipLesson.id == job.lesson_id,
        ClipLesson.organization_id == job.organization_id,
        ClipLesson.source_version == job.source_version,
        ClipLesson.finished_revision == job.finished_revision,
        ClipLesson.local_video_key == job.video_key,
        ClipLesson.vod_media_id == job.media_id,
    )
    statement = (
        update(ClipLessonAnalysis)
        .where(
            ClipLessonAnalysis.recording == job.recording,
            ClipLessonAnalysis.source_version == job.source_version,
            ClipLessonAnalysis.job_id == job.job_id,
            ClipLessonAnalysis.status == "processing",
            current_source.exists(),
        )
        .values(lease_until=datetime.now(UTC) + _LEASE, **changes)
        .returning(ClipLessonAnalysis.job_id)
        .execution_options(synchronize_session=False)
    )
    async with system_rls_session() as db:
        await lock_lesson(db, job.organization_id, job.lesson_id)
        if not await db.scalar(statement):
            raise _Superseded
        await db.commit()


async def _transcribe(job: AnalysisJob) -> providers.Items:
    if job.task_id:
        return await providers.collect_audio(job.task_id)
    async with staged_audio(job.video_key, job.file_id, job.output_prefix, job.ranges) as url:
        await _checkpoint(job)
        task_id = await asyncio.to_thread(providers.submit_audio, url)
        await _checkpoint(job, task_id=task_id)
        return await providers.collect_audio(task_id)


async def _settle_clip_asr(job: AnalysisJob, cues: providers.Items, started: float) -> None:
    """Record clip-lesson ASR from cue duration and transcript length."""
    last_end_ms = 0
    transcript_chars = 0
    for cue in cues:
        end_ms = cue.get("end_ms")
        if isinstance(end_ms, int) and end_ms > last_end_ms:
            last_end_ms = end_ms
        transcript_chars += len(str(cue.get("text") or ""))
    usage = audio_proxy_tokens(max(1.0, last_end_ms / 1000.0), transcript_chars)
    try:
        await settle_media_usage(
            user_id=job.user_id,
            organization_id=job.organization_id,
            request_type="clip_lesson_asr",
            model_alias="qwen-audio-3.1-asr-flash-filetrans",
            usage_data=usage,
            endpoint_path="/api/clip-teaching/{lesson_id}/analysis",
            response_time=max(0.0, time.monotonic() - started),
            bill_coins=True,
        )
    except (*BACKGROUND_INFRA_ERRORS, SQLAlchemyError) as exc:
        logger.warning("Clip analysis ASR usage record failed lesson=%s: %s", job.lesson_id, exc)


async def _generate(job: AnalysisJob) -> None:
    """Checkpoint paid results before publishing, so upload failures need only a retry."""
    cues = job.cues
    if not cues:
        asr_started = time.monotonic()
        cues = await _transcribe(job)
        await _settle_clip_asr(job, cues, asr_started)
        await _checkpoint(job, cues=cues, task_id=None)
    persist = not storage.uses_local_disk()
    if persist:
        key = cos.cos_object_key(f"{job.output_prefix}/captions.json")
        if not await asyncio.to_thread(cos.put_json, key, {"timebase": "sequence", "cues": cues}, acl="private"):
            raise OSError("Caption upload failed")
    activities = job.activities
    if not activities:
        if persist:
            await _checkpoint(job)
        activities = await providers.teaching_activities(cues, job.user_id, job.organization_id)
        if persist:
            await _checkpoint(job, activities=activities)
    if persist:
        key = cos.cos_object_key(f"{job.output_prefix}/activities.json")
        payload = {"timebase": "sequence", "activities": activities}
        if not await asyncio.to_thread(cos.put_json, key, payload, acl="private"):
            raise OSError("Activity upload failed")
    await _checkpoint(job, status="ready", activities=activities)


async def _run_with_lease(job: AnalysisJob) -> None:
    work = asyncio.create_task(_generate(job))
    try:
        while not work.done():
            done, _ = await asyncio.wait({work}, timeout=_HEARTBEAT_SECONDS)
            if not done:
                await _checkpoint(job)
        await work
    finally:
        if not work.done():
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)


async def run_analysis(job: AnalysisJob) -> None:
    """On retry, reuse a submitted ASR task or the persisted transcript before calling Qwen."""
    try:
        # Consume the dispatch token once, even if a task is delivered to two workers.
        worker_id = str(uuid4())
        await _checkpoint(job, job_id=worker_id)
        job = replace(job, job_id=worker_id)
        await _run_with_lease(job)
    except _Superseded:
        return
    except _ERRORS as exc:
        logger.warning("Clip analysis failed lesson=%s error=%s", job.lesson_id, type(exc).__name__)
        # Transient download/poll failures retain the provider id for a free resume.
        reset = {"task_id": None} if isinstance(exc, TranscriptionFailed) else {}
        try:
            await _checkpoint(job, status="failed", **reset)
        except _Superseded:
            return
        except SQLAlchemyError:
            logger.warning("Clip analysis checkpoint unavailable; lease will expire lesson=%s", job.lesson_id)
