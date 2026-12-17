"""In-memory lesson questions for exercising real submissions without any COS access."""

from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from services.features.training_center import lesson_quiz
from services.features.training_center.quiz_bank import QuizBank, QuizQuestion


def quiz_bank(lesson_id: str) -> QuizBank:
    """Use a known, distinct answer per question to check both permutations."""
    return QuizBank(
        lesson_id=lesson_id,
        revision="a" * 64,
        questions=tuple(
            QuizQuestion(cue=i, stem=f"Question {i}", choices=("One", "Two", "Three", "Four"), correct=i % 4)
            for i in range(20)
        ),
    )


async def finish_quiz(db: AsyncSession, lesson_id: str) -> None:
    """Finish a real quiz with no correct answers; the lesson still earns credit."""
    with (
        patch.object(lesson_quiz, "ensure_shared_catalog", AsyncMock()),
        patch.object(lesson_quiz, "load_quiz", return_value=quiz_bank(lesson_id)),
    ):
        step = await lesson_quiz.lesson_quiz(db, 1, lesson_id)
        for _ in range(20):
            index = int(step["stem"].split()[-1])
            wrong = step["choices"].index("Two" if index % 4 == 0 else "One")
            answer = lesson_quiz.QuizAnswer(token=step["token"], choice=wrong)
            step = await lesson_quiz.lesson_quiz(db, 1, lesson_id, answer)
        assert step == {"total": 20, "correct": 0}
