"""Private, content-addressed review files. The database selects the current pair."""

import hashlib
from typing import Any

from models.domain.training_center import TrainingCenterJob
from services.features.training_center.course_cover import MAX_COVER_BYTES, cover_type
from services.features.training_center.course_storage import course_prefix, cover_key_allowed
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.quiz_bank import MAX_QUIZ_BYTES, QuizBank, QuizQuestion
from services.features.training_center.studio_content import render_captions
from services.features.training_center.studio_upload import video_key
from services.features.training_center.transcript import Transcript, parse_transcript
from services.utils.tencent_cos_client import get_object_bytes, upload_bytes

_MAX_CAPTIONS = 524288


def _draft_key(job: TrainingCenterJob, digest: str) -> str:
    return f"{course_prefix(job.course_id)}studio/{job.id}/{digest}"


def _save(job: TrainingCenterJob, raw: bytes, limit: int) -> str:
    if not raw or len(raw) > limit:
        raise TrainingCenterError("bad_quiz" if limit == MAX_QUIZ_BYTES else "bad_captions")
    digest = hashlib.sha256(raw).hexdigest()
    if not upload_bytes(raw, _draft_key(job, digest), content_type="application/octet-stream"):
        raise TrainingCenterError("upload_failed")
    return digest


def _read(job: TrainingCenterJob, digest: str, limit: int) -> bytes:
    raw = get_object_bytes(_draft_key(job, digest), max_bytes=limit + 1)
    if not raw or len(raw) > limit or hashlib.sha256(raw).hexdigest() != digest:
        raise TrainingCenterError("catalog_unavailable")
    return raw


def read_thumbnail(job: TrainingCenterJob) -> tuple[bytes, str]:
    """Only the normalized cover for this job's course may be served or promoted."""
    if not cover_key_allowed(job.thumbnail_key, job.course_id):
        raise TrainingCenterError("not_found")
    raw = get_object_bytes(job.thumbnail_key, max_bytes=MAX_COVER_BYTES + 1)
    if not raw:
        raise TrainingCenterError("not_found")
    return raw, cover_type(raw)


def stage_captions(job: TrainingCenterJob, raw: bytes) -> Transcript:
    """Checkpoint ASR before starting quiz generation so retry never repeats completed work."""
    transcript = parse_transcript(raw, video_key(job), job.duration_ms)
    if not transcript:
        raise TrainingCenterError("bad_captions")
    job.caption_digest = _save(job, raw, _MAX_CAPTIONS)
    job.quiz_digest = ""
    return transcript


def stage_quiz(job: TrainingCenterJob, transcript: Transcript, bank: QuizBank) -> None:
    """The worker and editor use the same validation as the learner quiz."""
    try:
        bank.check_source(job.id, transcript)
    except ValueError as exc:
        raise TrainingCenterError("bad_quiz") from exc
    job.quiz_digest = _save(job, bank.model_dump_json().encode(), MAX_QUIZ_BYTES)


def read_captions(job: TrainingCenterJob) -> tuple[bytes, Transcript]:
    """Recheck the exact bytes, including the MP4 binding, on every review or release."""
    raw = _read(job, job.caption_digest, _MAX_CAPTIONS)
    transcript = parse_transcript(raw, video_key(job), job.duration_ms)
    if not transcript:
        raise TrainingCenterError("bad_captions")
    return raw, transcript


def read_bank(job: TrainingCenterJob, transcript: Transcript) -> QuizBank:
    """Refuse an outdated or mismatched answer bank even if the job once passed review."""
    try:
        bank = QuizBank.model_validate_json(_read(job, job.quiz_digest, MAX_QUIZ_BYTES))
        bank.check_source(job.id, transcript)
    except ValueError as exc:
        raise TrainingCenterError("bad_quiz") from exc
    return bank


def review_data(job: TrainingCenterJob) -> dict[str, Any]:
    """Only the author router exposes these answer keys, never the learner endpoints."""
    result: dict[str, Any] = {"version": job.version, "cues": [], "questions": []}
    if job.caption_digest:
        _, transcript = read_captions(job)
        result["cues"] = [{"start_ms": cue.start_ms, "text": cue.text} for cue in transcript.cues]
        if job.quiz_digest:
            result["questions"] = read_bank(job, transcript).model_dump(mode="json")["questions"]
    return result


def revise(job: TrainingCenterJob, cues: list[tuple[int, str]], questions: list[QuizQuestion]) -> None:
    """Use a reviewed bank or explicitly enqueue a fresh one for the corrected transcript."""
    if job.state not in {"ready", "failed"} or not job.duration_ms:
        raise TrainingCenterError("conflict")
    raw = render_captions(video_key(job), job.duration_ms, cues)
    transcript = stage_captions(job, raw)
    if questions:
        try:
            bank = QuizBank(lesson_id=job.id, revision=transcript.revision, questions=tuple(questions))
        except ValueError as exc:
            raise TrainingCenterError("bad_quiz") from exc
        stage_quiz(job, transcript, bank)
    job.state = "ready" if job.quiz_digest else "queued"
    job.error = ""
    job.version += 1
