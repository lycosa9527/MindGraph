"""Lesson assessments: content contracts, account scoping, retries and completion."""

import runpy
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession

from alembic.migration import MigrationContext
from alembic.operations import Operations
from models.domain.registry import (
    Base,
    TrainingCenterActivity,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterWatch,
)
from services.features.training_center import lesson_quiz, store
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.lesson_quiz import QuizAnswer
from services.features.training_center.quiz_bank import QuizQuestion, quiz_key
from services.features.training_center.transcript import Cue, Transcript
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from tests.training_center_quiz_support import quiz_bank

_LESSON = SECTIONS[0].lesson_id


@pytest_asyncio.fixture(name="db")
async def _db(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Two accounts, both at exactly 95%, in an isolated database."""
    monkeypatch.setattr(lesson_quiz, "ensure_shared_catalog", AsyncMock())
    monkeypatch.setattr(store, "ensure_shared_catalog", AsyncMock())
    monkeypatch.setattr(lesson_quiz, "load_quiz", Mock(return_value=quiz_bank(_LESSON)))
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("training_center_")]
        Base.metadata.create_all(connection, tables=tables)
    async with AsyncSession(expire_on_commit=False) as session:
        session.sync_session.bind = engine
        session.add(TrainingCenterCourse(id=COURSE_ID, title="Course", status="published"))
        session.add(
            TrainingCenterLesson(
                id=_LESSON,
                course_id=COURSE_ID,
                title="Lesson",
                status="published",
                duration_ms=10_000,
                object_key=SECTIONS[0].object_key,
            )
        )
        for user in (1, 2):
            session.add(
                TrainingCenterWatch(
                    user_id=user,
                    lesson_id=_LESSON,
                    watched_ranges=[[0, 9500]],
                    credited_ms=9500,
                    last_position_ms=9500,
                    max_position_ms=9500,
                )
            )
        await session.commit()
        yield session
    engine.dispose()


@pytest.mark.asyncio
async def test_video_gate_on_open_and_each_answer(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """A bookmark at the end with a coverage gap must not even fetch the quiz."""
    bank = Mock(return_value=quiz_bank(_LESSON))
    monkeypatch.setattr(lesson_quiz, "load_quiz", bank)
    with pytest.raises(TrainingCenterError, match="quiz_locked"):
        await lesson_quiz.lesson_quiz(db, 3, _LESSON)
    watch = await db.get(TrainingCenterWatch, (1, _LESSON))
    assert watch
    watch.watched_ranges = [[0, 5000], [5501, 10000]]
    watch.last_position_ms = watch.max_position_ms = watch.credited_ms = 10_000
    await db.commit()
    with pytest.raises(TrainingCenterError, match="quiz_locked"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    bank.assert_not_called()
    watch.watched_ranges = [[0, 5000], [5500, 10000]]
    await db.commit()
    step = await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    answer = QuizAnswer(token=step["token"], choice=0)
    lesson = await db.get(TrainingCenterLesson, _LESSON)
    assert lesson
    lesson.duration_ms += 1
    await db.commit()
    with pytest.raises(TrainingCenterError, match="quiz_locked"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    lesson.duration_ms -= 1
    lesson.status = "draft"
    await db.commit()
    with pytest.raises(TrainingCenterError, match="quiz_locked"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    assert watch.quiz_score is None


@pytest.mark.asyncio
async def test_independent_shuffles_and_stable_resume(db: AsyncSession) -> None:
    """Each account sees a separate random order and can only answer its own current question."""
    first = await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    second = await lesson_quiz.lesson_quiz(db, 2, _LESSON)
    assert set(first) == {"index", "total", "token", "stem", "choices"}
    assert first["token"] != second["token"]
    rows = (await db.scalars(select(TrainingCenterWatch))).all()
    left, right = (row.quiz_attempt for row in rows)
    assert left and right
    assert sorted(left["order"]) == sorted(right["order"]) == list(range(20))
    assert left["order"] != right["order"] and left["options"] != right["options"]
    assert all(sorted(order) == [0, 1, 2, 3] for order in left["options"] + right["options"])
    answer = QuizAnswer(token=first["token"], choice=2)
    with pytest.raises(TrainingCenterError, match="quiz_changed"):
        await lesson_quiz.lesson_quiz(db, 2, _LESSON, answer)
    assert await lesson_quiz.lesson_quiz(db, 2, _LESSON) == second
    following = await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    assert following["index"] == 2
    with pytest.raises(TrainingCenterError, match="quiz_changed"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    db.expunge_all()
    assert await lesson_quiz.lesson_quiz(db, 1, _LESSON) == following
    detail = await store.lesson_detail(db, 1, _LESSON, author=False)
    assert detail["quiz_answered"] == 1 and not detail["complete"] and "quiz_attempt" not in detail


@pytest.mark.asyncio
async def test_all_answers_required_and_graded_once(db: AsyncSession) -> None:
    """The twentieth response alone marks completion; a retry does not add another event."""
    assert (await store.ensure_settings(db)).watch_percent == 95
    step = await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    bank = quiz_bank(_LESSON)
    by_stem = {q.stem: q.choices[q.correct] for q in bank.questions}
    answer = None
    for i in range(20):
        assert step["index"] == i + 1 and step["total"] == 20
        choice = step["choices"].index(by_stem.pop(step["stem"]))
        answer = QuizAnswer(token=step["token"], choice=choice)
        detail = await store.lesson_detail(db, 1, _LESSON, author=False)
        assert not detail["complete"] and detail["quiz_answered"] == i
        step = await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    assert step == {"total": 20, "correct": 20} and not by_stem
    assert await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer) == step
    assert await lesson_quiz.lesson_quiz(db, 1, _LESSON) == step
    assert (await db.scalars(select(TrainingCenterActivity))).one().kind == "completed"
    assert (await store.lesson_detail(db, 1, _LESSON, author=False))["complete"]
    assert not (await store.lesson_detail(db, 2, _LESSON, author=False))["complete"]


@pytest.mark.asyncio
async def test_bank_change_never_grades_against_different_questions(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing assets fail closed. A new revision requires reopening a fresh paper."""
    first = await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    answer = QuizAnswer(token=first["token"], choice=0)
    monkeypatch.setattr(lesson_quiz, "load_quiz", Mock(side_effect=OSError))
    with pytest.raises(TrainingCenterError, match="quiz_unavailable"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    updated = quiz_bank(_LESSON).model_copy(update={"revision": "b" * 64})
    monkeypatch.setattr(lesson_quiz, "load_quiz", Mock(return_value=updated))
    with pytest.raises(TrainingCenterError, match="quiz_changed"):
        await lesson_quiz.lesson_quiz(db, 1, _LESSON, answer)
    reopened = await lesson_quiz.lesson_quiz(db, 1, _LESSON)
    assert reopened["index"] == 1 and reopened["token"] != first["token"]


def test_bank_alignment_and_choice_validation() -> None:
    """Do not accept unrelated transcripts, citations or ambiguous option sets."""
    assert quiz_key(SECTIONS[0].object_key).endswith("/chapter-01.quiz.json")
    with pytest.raises(ValueError):
        quiz_key("other.mp4")
    cues = tuple(Cue(i, i, i + 1, "source") for i in range(20))
    bank = quiz_bank(_LESSON)
    transcript = Transcript(bank.revision, cues)
    bank.check_source(_LESSON, transcript)
    for source in [Transcript(bank.revision, cues[:-1]), Transcript("b" * 64, cues)]:
        with pytest.raises(ValueError):
            bank.check_source(_LESSON, source)
    with pytest.raises(ValueError):
        bank.check_source("other", transcript)
    with pytest.raises(ValidationError):
        QuizQuestion(cue=0, stem="Invalid", choices=("A", " a", "B", "C"), correct=0)


@pytest.mark.parametrize(("legacy", "before", "after"), [(False, 90, 95), (True, 90, 90), (False, 85, 85)])
def test_quiz_migration_keeps_existing_coverage(legacy: bool, before: int, after: int) -> None:
    """No existing watch is silently promoted to a completed quiz."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0204_lesson_quizzes.py"
    rev = runpy.run_path(str(path))
    assert (rev["down_revision"], rev["revision"]) == ("0203", "0204")
    engine = create_engine("sqlite://")
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        conn.exec_driver_sql("CREATE TABLE training_center_settings (id TEXT, watch_percent INTEGER)")
        conn.exec_driver_sql("INSERT INTO training_center_settings VALUES ('default', ?)", (before,))
        conn.exec_driver_sql("CREATE TABLE training_center_lessons (object_key TEXT)")
        if legacy:
            conn.exec_driver_sql("INSERT INTO training_center_lessons VALUES (NULL)")
        conn.exec_driver_sql("CREATE TABLE training_center_watches (credited_ms INTEGER)")
        conn.exec_driver_sql("INSERT INTO training_center_watches VALUES (9500)")
        rev["upgrade"]()
        assert conn.exec_driver_sql("SELECT watch_percent FROM training_center_settings").scalar() == after
        assert conn.exec_driver_sql("SELECT * FROM training_center_watches").one() == (9500, None, None, None)
        rev["downgrade"]()
        assert conn.exec_driver_sql("SELECT * FROM training_center_watches").one() == (9500,)
    engine.dispose()
