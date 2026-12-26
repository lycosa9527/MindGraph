"""Transcribe a captured lesson video and fill the teaching-design document.

The browser uploads the audio it already fetched. This module stores a short
job, transcribes it with Qwen-Audio 3.1, and fills the BNU teaching-design
template with Qwen 3.8 Flash, including the 思维训练点 table. 环节1–3 land
in the activity table; a fourth stage is written under 学习活动设计.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from models.common import LLMModel
from services.features.media_usage import track_knowledge_media_usage
from services.knowledge.audio_transcription import transcribe_audio_file
from services.knowledge.extension_video_audio import (
    VideoLessonError,
    audio_payload_code,
    lesson_audio_path,
)
from services.llm import llm_service
from services.mindmate.teaching_design_docx import build_teaching_design_docx
from services.mindmate.teaching_design_llm import extract_json_object, spec_from_mapping
from services.mindmate.teaching_design_models import (
    ActivityStage,
    TeachingDesignSpec,
    ThinkingPointRow,
)
from services.mindmate.teaching_design_template_store import DOCX_READ_ERRORS
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES, REDIS_ERRORS
from services.utils.typing_helpers import redis_decode

logger = logging.getLogger(__name__)

# Long lessons need the file-transcription model. Fun-ASR Flash stops at 5 minutes.
VIDEO_LESSON_ASR_MODEL = "qwen-audio-3.1-asr-flash-filetrans"
VIDEO_LESSON_LLM_MODEL = LLMModel.QWEN38_FLASH.value

_JOB_TTL_SEC = 7200
_KEY_PREFIX = "ext:video-lesson:"
_MAX_STAGES = 4
_THINKING_LIMITS = (
    ("问题情境", 3),
    ("认知冲突", 3),
    ("思维可视化", 2),
    ("变式运用", 2),
)
_THINKING_INTENT_CHARS = 100
_TRANSCRIPT_CHARS = 20000
_DOCX_ERRORS = (*DOCX_READ_ERRORS, OSError, ValueError)

_SYSTEM_PROMPT = (
    "你根据课堂视频的转写稿填写北师大思维课堂教案的 JSON。"
    "课程名称用转写里说出的课文课题。视频标题只在转写没有课题时使用。"
    "只写转写里出现或课堂上直接能看出的内容。看不出的字段用空字符串或空数组。"
    "不要编造课标原文、传统教法的痛点、没有写下的板书、没有布置的作业、没有使用的学习单。"
    "思维训练点必须能指回转写中的具体问题或活动。某一类这节课没有，就不要为了凑满表格而写。"
    "只输出一个 JSON 对象。"
)

_USER_PROMPT = """视频标题：{title}

转写稿：
{transcript}

只输出一个 JSON 对象，字段如下。
title, grade, subject, textbook, period, school, teacher,
summary, content_analysis, learner_analysis, objectives, structure,
board_design, homework, materials,
thinking_points: [{{"category":"问题情境|认知冲突|思维可视化|变式运用","point":"","intent":""}}],
activities: [{{"title":"","teacher_actions":[""],"student_actions":[""],"intent":""}}]

约束：
- grade、subject、textbook、period 只填转写里说清的学段年级、学科、教材和课时。学校和教师姓名转写里没有就留空。
- summary 用 200 到 400 字写这节课实际做了什么、用了什么方法、形成了什么特色。不要写转写里没有的传统教法痛点。
- content_analysis 写课文在单元中的位置和教师点明的内容关联。不引用转写里没有的课标条文。
- learner_analysis 只写教师提到或课堂上直接表现出来的已有基础和困难。
- objectives 是一个字符串，2 到 5 条，每条一行，用“说出、读出、比较、讲述”这类可见行为。只有反复训练或教师明确强调的，才在条目前写（重点）或（难点）。
- structure 按时间顺序用“→”连接环节名称。不要声称使用了转写里没有的思维导图或流程图。
- thinking_points 的 category 只能是这四个词。问题情境最多 3 条，认知冲突最多 3 条。
  思维可视化最多 2 条，变式运用最多 2 条。point 写课堂上的具体问题或任务。
  intent 不超过 100 字。没有依据的类别不要写。
- activities 按时间顺序写 3 到 4 个。每个环节的 teacher_actions、student_actions 各 1 到 2 条。每条都能在转写里找到对应发言。
- board_design 只写教师当场写下或要求学生书写的字，例如课题和生字。没有就留空。不要补转写里没有的板书结构。
- homework 只写教师当堂布置的作业。没有就留空。
- materials 只写课堂上实际使用的资料、图片、注释或学习单。没有就留空。
"""


def video_lesson_root() -> Path:
    """Directory that holds one folder per export."""
    root = Path(tempfile.gettempdir()) / "mindgraph-video-lesson"
    root.mkdir(parents=True, exist_ok=True)
    return root


def video_transcript_markdown(title: str, transcript: str) -> str:
    """Speech as the markdown document stored for 文档生成.

    A heading is added once. A transcript that is already a markdown document
    is kept, so the mind map and COS receive the same text.
    """
    body = (transcript or "").strip()
    if not body:
        return ""
    if body.startswith("# "):
        return body
    heading = " ".join((title or "").split())[:80] or "视频转写"
    return f"# {heading}\n\n{body}"


def video_mindmap_binding(
    source_kind: str,
    title: str,
    transcript: str,
) -> tuple[str, Literal["web", "document"], Literal["web", "video"]]:
    """Return the markdown, the generation prompt, and the COS source.

    A soundtrack is one markdown document. The mind map uses the document
    prompt, the same one as 文档生成. COS records the source as video so the
    canvas locks the diagram as a document.
    """
    text = (transcript or "").strip()
    if source_kind == "video":
        return video_transcript_markdown(title, text), "document", "video"
    return text, "web", "web"


def asr_language_hints(language: str) -> list[str]:
    """DashScope language hint from the extension UI language."""
    code = (language or "").strip().lower()
    if code.startswith("zh"):
        return ["zh"]
    if code.startswith("en"):
        return ["en"]
    return ["zh", "en"]


def _fallback_stage_title(language: str) -> str:
    """One stage title when the model returns no activities."""
    if (language or "").lower().startswith("en"):
        return "Lesson"
    return "课堂讲解"


def _stage_has_text(stage: ActivityStage) -> bool:
    """True when a stage has something to print."""
    if stage.title.strip() or stage.intent.strip():
        return True
    actions = stage.teacher_actions + stage.student_actions
    return any(item.strip() for item in actions)


def _limit_thinking_points(rows: list[ThinkingPointRow]) -> list[ThinkingPointRow]:
    """Keep only the template's four categories, and only as many rows as the table has."""
    limits = dict(_THINKING_LIMITS)
    grouped: dict[str, list[ThinkingPointRow]] = {category: [] for category in limits}
    for row in rows:
        category = row.category.strip()
        point = row.point.strip()
        bucket = grouped.get(category)
        if bucket is None or not point or len(bucket) >= limits[category]:
            continue
        row.category = category
        row.point = point
        row.intent = row.intent.strip()[:_THINKING_INTENT_CHARS]
        bucket.append(row)
    kept: list[ThinkingPointRow] = []
    for category in limits:
        kept.extend(grouped[category])
    return kept


def limit_lesson_stages(
    spec: TeachingDesignSpec,
    *,
    title: str,
    teacher_name: str,
    language: str,
) -> TeachingDesignSpec:
    """Keep four stages so 环节4 is the overflow section, not a fifth block."""
    kept: list[ActivityStage] = []
    for item in spec.activities:
        if not _stage_has_text(item):
            continue
        kept.append(item)
        if len(kept) == _MAX_STAGES:
            break
    if not kept:
        fallback = (spec.summary or title or _fallback_stage_title(language)).strip()
        kept.append(
            ActivityStage(
                title=_fallback_stage_title(language),
                teacher_actions=[fallback or _fallback_stage_title(language)],
            )
        )
    spec.activities = kept
    spec.thinking_points = _limit_thinking_points(spec.thinking_points)
    if not spec.title.strip():
        spec.title = title.strip()[:80]
    if teacher_name.strip() and not spec.teacher.strip():
        spec.teacher = teacher_name.strip()[:80]
    return spec


def _job_key(job_id: str) -> str:
    """Redis key for one export. The id is generated here, not taken from a path."""
    return f"{_KEY_PREFIX}{job_id}"


def _optional_int(value: object) -> int | None:
    """JSON numbers come back as int. Booleans are not ids."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    return None


async def _write_job(job_id: str, record: dict[str, object]) -> bool:
    """Store the job for two hours. False when Redis is down."""
    try:
        client = get_async_redis()
        stored = await client.set(_job_key(job_id), json.dumps(record), ex=_JOB_TTL_SEC)
    except REDIS_ERRORS as exc:
        logger.warning("[VideoLesson] redis write failed job=%s: %s", job_id, exc)
        return False
    return bool(stored)


async def _read_job(job_id: str) -> dict[str, object] | None:
    """Return the stored job, or None on a miss or a Redis error."""
    try:
        client = get_async_redis()
        raw = redis_decode(await client.get(_job_key(job_id)))
    except REDIS_ERRORS as exc:
        logger.warning("[VideoLesson] redis read failed job=%s: %s", job_id, exc)
        return None
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except JSON_PARSE_ERRORS:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


async def _merge(job_id: str, **fields: object) -> bool:
    """Update fields on the current record. False when the job or Redis is gone."""
    record = await _read_job(job_id)
    if record is None:
        return False
    record.update(fields)
    return await _write_job(job_id, record)


def _remove_tree(path: Path) -> None:
    """Delete a job folder. A leftover file is not worth failing the export."""
    try:
        shutil.rmtree(path)
    except OSError as exc:
        logger.info("[VideoLesson] cleanup %s: %s", path, exc)


def _safe_under_root(raw: object, *, suffix: str = "") -> Path | None:
    """Accept only a path we created under the lesson temp root."""
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw).resolve()
    root = video_lesson_root().resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    if suffix and path.suffix != suffix:
        return None
    return path


def _safe_work_dir(record: dict[str, object]) -> Path | None:
    """Job folder from the record, when it is still on disk."""
    path = _safe_under_root(record.get("work_dir"))
    if path is None or not path.is_dir():
        return None
    return path


async def _fail(job_id: str, code: str) -> None:
    """Record the error and drop the uploaded bytes."""
    record = await _read_job(job_id)
    work = _safe_work_dir(record) if record else None
    await _merge(job_id, stage="error", error=code, docx_path="")
    if work is not None:
        _remove_tree(work)


def _user_matches(record: dict[str, object], user_id: int) -> bool:
    """True when this signed-in user owns the job."""
    owner = record.get("user_id")
    return isinstance(owner, int) and not isinstance(owner, bool) and owner == user_id


async def _job_for_user(job_id: str, user_id: int) -> dict[str, object]:
    """Load a job or raise not-found, including for another user's id."""
    record = await _read_job(job_id)
    if record is None or not _user_matches(record, user_id):
        raise VideoLessonError("job_not_found")
    return record


async def create_video_lesson_job(
    raw: bytes,
    *,
    user_id: int,
    organization_id: int | None,
    title: str,
    teacher_name: str,
    language: str,
    purpose: str = "lesson",
) -> str:
    """Save the upload and return a job id. Transcription runs after the response."""
    code = audio_payload_code(len(raw))
    if code:
        raise VideoLessonError(code)
    job_id = secrets.token_urlsafe(18)
    work = Path(tempfile.mkdtemp(prefix="job-", dir=video_lesson_root()))
    source = work / "source.bin"
    try:
        await asyncio.to_thread(source.write_bytes, raw)
    except OSError as exc:
        _remove_tree(work)
        raise VideoLessonError("save_failed") from exc
    record: dict[str, object] = {
        "user_id": user_id,
        "organization_id": organization_id,
        "stage": "transcribing",
        "error": "",
        "title": title[:200],
        "teacher_name": teacher_name[:80],
        "language": (language or "zh")[:16],
        "purpose": purpose if purpose == "transcript" else "lesson",
        "work_dir": str(work),
        "docx_path": "",
        "transcript": "",
    }
    if not await _write_job(job_id, record):
        _remove_tree(work)
        raise VideoLessonError("redis_unavailable")
    return job_id


async def spec_from_transcript(
    *,
    title: str,
    transcript: str,
    user_id: int | None,
    organization_id: int | None,
    teacher_name: str,
    language: str,
) -> TeachingDesignSpec:
    """Map a transcript onto the teaching-design spec. Raises when the JSON is unusable."""
    clipped = transcript.strip()[:_TRANSCRIPT_CHARS]
    shown_title = title.strip() or "（无）"
    logger.info("[VideoLesson] llm start user=%s chars=%s", user_id, len(clipped))
    raw = await llm_service.chat(
        prompt=_USER_PROMPT.format(title=shown_title, transcript=clipped),
        system_message=_SYSTEM_PROMPT,
        model=VIDEO_LESSON_LLM_MODEL,
        temperature=0.2,
        max_tokens=8000,
        user_id=user_id,
        organization_id=organization_id,
        request_type="extension_video_teaching_design",
        endpoint_path="/api/extension/video_teaching_design",
        use_knowledge_base=False,
        response_format={"type": "json_object"},
    )
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    text = str(raw).strip()
    if not text:
        raise ValueError("empty_llm_response")
    spec = spec_from_mapping(extract_json_object(text))
    return limit_lesson_stages(
        spec,
        title=title,
        teacher_name=teacher_name,
        language=language,
    )


async def _write_docx(job_id: str, record: dict[str, object], transcript: str, work: Path) -> None:
    """Fill the template and mark the job ready to download."""
    try:
        spec = await spec_from_transcript(
            title=str(record.get("title") or ""),
            transcript=transcript,
            user_id=_optional_int(record.get("user_id")),
            organization_id=_optional_int(record.get("organization_id")),
            teacher_name=str(record.get("teacher_name") or ""),
            language=str(record.get("language") or "zh"),
        )
    except LLM_CALL_FAILURES as exc:
        raise VideoLessonError("llm_failed") from exc
    try:
        docx = await asyncio.to_thread(build_teaching_design_docx, spec)
        docx_path = work / "lesson.docx"
        await asyncio.to_thread(docx_path.write_bytes, docx)
    except _DOCX_ERRORS as exc:
        raise VideoLessonError("docx_failed") from exc
    course = spec.title.strip()[:200]
    wrote = await _merge(
        job_id,
        stage="done",
        error="",
        docx_path=str(docx_path),
        title=course or str(record.get("title") or ""),
    )
    if not wrote:
        raise VideoLessonError("redis_unavailable")


async def run_video_lesson_job(job_id: str) -> None:
    """Transcribe the saved upload. A lesson plan continues into the docx. A transcript job stops here."""
    record = await _read_job(job_id)
    if record is None:
        logger.warning("[VideoLesson] missing job %s", job_id)
        return
    work = _safe_work_dir(record)
    if work is None:
        await _fail(job_id, "save_failed")
        return
    source = work / "source.bin"
    try:
        audio_path = await asyncio.to_thread(lesson_audio_path, source)
    except VideoLessonError as exc:
        await _fail(job_id, exc.code)
        return
    try:
        async with track_knowledge_media_usage(
            user_id=_optional_int(record.get("user_id")),
            organization_id=_optional_int(record.get("organization_id")),
            endpoint_path="/internal/extension-video-asr",
        ):
            transcript = await asyncio.to_thread(
                transcribe_audio_file,
                str(audio_path),
                asr_language_hints(str(record.get("language") or "")),
                VIDEO_LESSON_ASR_MODEL,
            )
    except (OSError, TimeoutError, ValueError) as exc:
        logger.warning("[VideoLesson] asr failed job=%s: %s", job_id, exc)
        await _fail(job_id, "asr_failed")
        return
    text = (transcript or "").strip()
    if not text:
        await _fail(job_id, "empty_transcript")
        return
    try:
        audio_path.unlink(missing_ok=True)
    except OSError as exc:
        logger.info("[VideoLesson] audio cleanup failed: %s", exc)
    if str(record.get("purpose") or "lesson") == "transcript":
        wrote = await _merge(
            job_id,
            stage="done",
            error="",
            transcript=video_transcript_markdown(str(record.get("title") or ""), text[:_TRANSCRIPT_CHARS]),
        )
        if not wrote:
            await _fail(job_id, "redis_unavailable")
        return
    await _merge(job_id, stage="writing")
    try:
        await _write_docx(job_id, record, text, work)
    except VideoLessonError as exc:
        logger.warning("[VideoLesson] write failed job=%s code=%s", job_id, exc.code)
        await _fail(job_id, exc.code)


async def read_video_lesson_status(job_id: str, user_id: int) -> dict[str, str]:
    """Stage the popup polls. The temp path stays on the server."""
    record = await _job_for_user(job_id, user_id)
    payload = {
        "stage": str(record.get("stage") or "error"),
        "error": str(record.get("error") or ""),
        "title": str(record.get("title") or ""),
    }
    if str(record.get("purpose") or "") == "transcript" and payload["stage"] == "done":
        payload["transcript"] = str(record.get("transcript") or "")
    return payload


async def read_video_lesson_docx(job_id: str, user_id: int) -> tuple[Path, str]:
    """Path of a finished docx owned by this user."""
    record = await _job_for_user(job_id, user_id)
    if str(record.get("stage") or "") != "done":
        raise VideoLessonError("not_ready")
    path = _safe_under_root(record.get("docx_path"), suffix=".docx")
    if path is None or not path.is_file():
        raise VideoLessonError("job_not_found")
    title = str(record.get("title") or "").strip() or "lesson"
    return path, title
