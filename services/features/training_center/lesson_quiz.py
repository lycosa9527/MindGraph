"""One server-shuffled, resumable quiz per learner and shared lesson."""

import asyncio
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import (
    TrainingCenterActivity,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterWatch,
)
from services.features.training_center.coverage import LessonRequirement
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.quiz_bank import CHOICE_COUNT, QUESTION_COUNT, QuizBank, load_quiz
from services.features.training_center.shared_catalog import ensure_shared_catalog, object_key_allowed
from services.features.training_center.zgq_outline import lesson_fields
from utils.db.session_open import release_open_transaction


class QuizAnswer(BaseModel):
    """Accept only a displayed position for the current, single-use question token."""

    model_config = ConfigDict(extra="forbid", strict=True)
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    choice: int = Field(ge=0, lt=CHOICE_COUNT)


@dataclass
class _Attempt:
    """Store only permutations and answers in the learner database, not the COS content."""

    digest: str
    order: list[int]
    options: list[list[int]]
    answers: list[int]
    token: str

    @classmethod
    def start(cls, digest: str) -> "_Attempt":
        """Randomize all twenty stems and each set of four options independently."""
        rng = secrets.SystemRandom()
        order = rng.sample(range(QUESTION_COUNT), QUESTION_COUNT)
        options = [rng.sample(range(CHOICE_COUNT), CHOICE_COUNT) for _ in order]
        return cls(digest, order, options, [], secrets.token_hex(16))

    def current(self, bank: QuizBank) -> dict[str, Any]:
        """The learner only sees one prompt, not its answer, citation or source index."""
        index = len(self.answers)
        question = bank.questions[self.order[index]]
        return {
            "total": QUESTION_COUNT,
            "index": index + 1,
            "token": self.token,
            "stem": question.stem,
            "choices": [question.choices[i] for i in self.options[index]],
        }

    def submit(self, answer: QuizAnswer) -> None:
        """A duplicate click or stale tab must not advance another question."""
        if not secrets.compare_digest(self.token, answer.token):
            raise TrainingCenterError("quiz_changed")
        selected = self.options[len(self.answers)][answer.choice]
        self.answers = [*self.answers, selected]
        self.token = secrets.token_hex(16)

    def score(self, bank: QuizBank) -> int:
        """Only grade a fully answered paper, including a zero-correct result."""
        return sum(bank.questions[i].correct == answer for i, answer in zip(self.order, self.answers, strict=True))


async def _eligible(
    db: AsyncSession, user_id: int, lesson_id: str, *, lock: bool
) -> tuple[TrainingCenterWatch, str, int]:
    """Even authors must watch the published lesson before seeing a live question."""
    stmt = (
        select(TrainingCenterWatch, TrainingCenterLesson, TrainingCenterCourse)
        .join(TrainingCenterLesson, TrainingCenterWatch.lesson_id == TrainingCenterLesson.id)
        .join(TrainingCenterCourse, TrainingCenterLesson.course_id == TrainingCenterCourse.id)
        .where(
            TrainingCenterWatch.user_id == user_id,
            TrainingCenterWatch.lesson_id == lesson_id,
            TrainingCenterCourse.status == "published",
            TrainingCenterLesson.status == "published",
        )
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update(of=TrainingCenterWatch)
    result = (await db.execute(stmt)).one_or_none()
    if result is None:
        raise TrainingCenterError("quiz_locked")
    watch, lesson, course = result
    key = lesson.object_key or ""
    if not object_key_allowed(key, course.id):
        raise TrainingCenterError("not_found")
    rule = LessonRequirement.from_fields(lesson_fields(course, lesson))
    if not rule.unique_coverage or not rule.video_complete(rule.clock(watch)):
        raise TrainingCenterError("quiz_locked")
    return watch, key, rule.duration_ms


def _finish(db: AsyncSession, watch: TrainingCenterWatch, score: int) -> None:
    """Commit the lesson milestone in the same transaction as the last answer."""
    now = datetime.now(UTC)
    watch.quiz_score = score
    watch.quiz_completed_at = now
    watch.last_activity_at = now
    db.add(
        TrainingCenterActivity(
            user_id=watch.user_id,
            lesson_id=watch.lesson_id,
            kind="completed",
            occurred_at=now,
            position_ms=watch.last_position_ms,
            credited_ms=watch.credited_ms,
        )
    )


async def lesson_quiz(
    db: AsyncSession, user_id: int, lesson_id: str, answer: QuizAnswer | None = None
) -> dict[str, Any]:
    """Open/resume, or accept one answer under the same lock as the playback writer."""
    await ensure_shared_catalog(db)
    watch, key, duration = await _eligible(db, user_id, lesson_id, lock=False)
    if watch.quiz_score is not None:
        return {"total": QUESTION_COUNT, "correct": watch.quiz_score}
    await release_open_transaction(db)
    try:
        bank = await asyncio.to_thread(load_quiz, lesson_id, key, duration)
    except (OSError, ValueError) as exc:
        raise TrainingCenterError("quiz_unavailable") from exc
    watch, current_key, current_duration = await _eligible(db, user_id, lesson_id, lock=True)
    if (key, duration) != (current_key, current_duration):
        raise TrainingCenterError("quiz_changed")
    if watch.quiz_score is not None:
        return {"total": QUESTION_COUNT, "correct": watch.quiz_score}
    saved = watch.quiz_attempt
    if not saved or saved["digest"] != bank.digest:
        if answer is not None:
            raise TrainingCenterError("quiz_changed")
        attempt = _Attempt.start(bank.digest)
    else:
        attempt = _Attempt(**saved)
        if answer is None:
            return attempt.current(bank)
        attempt.submit(answer)
        watch.last_activity_at = datetime.now(UTC)
    watch.quiz_attempt = asdict(attempt)
    if len(attempt.answers) == QUESTION_COUNT:
        score = attempt.score(bank)
        _finish(db, watch, score)
        result = {"total": QUESTION_COUNT, "correct": score}
    else:
        result = attempt.current(bank)
    await db.commit()
    return result
