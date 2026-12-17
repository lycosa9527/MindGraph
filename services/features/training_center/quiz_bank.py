"""Private, transcript-bound lesson quizzes. Never serialize a bank to a learner."""

import hashlib
from functools import lru_cache
from time import monotonic
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.features.training_center.shared_catalog import object_key_allowed
from services.features.training_center.transcript import Transcript, load_transcript
from services.utils.tencent_cos_client import get_object_bytes

QUESTION_COUNT = 20
CHOICE_COUNT = 4
MAX_QUIZ_BYTES = 64 * 1024
_Choice = Annotated[str, Field(min_length=1, max_length=200)]


def quiz_key(object_key: str) -> str:
    """Derive the sidecar only from an authorized, course-scoped MP4 key."""
    if not object_key_allowed(object_key):
        raise ValueError("Invalid lesson key")
    return f"{object_key[:-4]}.quiz.json"


class QuizQuestion(BaseModel):
    """One source citation and a single correct position in the private option list."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, frozen=True)
    cue: int = Field(ge=0)
    stem: str = Field(min_length=5, max_length=300)
    choices: tuple[_Choice, ...] = Field(min_length=CHOICE_COUNT, max_length=CHOICE_COUNT)
    correct: int = Field(ge=0, lt=CHOICE_COUNT)

    @model_validator(mode="after")
    def distinct_choices(self) -> Self:
        """Reject visually identical choices."""
        if len({"".join(choice.split()).casefold() for choice in self.choices}) != CHOICE_COUNT:
            raise ValueError("Duplicate choices")
        return self


class QuizBank(BaseModel):
    """The transcript hash binds the reviewed questions to one version of a lesson."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    lesson_id: str
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    questions: tuple[QuizQuestion, ...] = Field(min_length=QUESTION_COUNT, max_length=QUESTION_COUNT)

    @property
    def digest(self) -> str:
        """Editorial changes to choices or answer keys must not regrade an old shuffle."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def check_source(self, lesson_id: str, transcript: Transcript) -> None:
        """Require twenty distinct prompts and real citations from this lesson."""
        if lesson_id != self.lesson_id or transcript.revision != self.revision:
            raise ValueError("Quiz source mismatch")
        if len({"".join(q.stem.split()).casefold() for q in self.questions}) != QUESTION_COUNT:
            raise ValueError("Duplicate questions")
        cues = {question.cue for question in self.questions}
        if len(cues) != QUESTION_COUNT or max(cues) >= len(transcript.cues):
            raise ValueError("Missing or duplicate transcript citation")


@lru_cache(maxsize=64)
def _read_bank(lesson_id: str, object_key: str, duration_ms: int, _minute: int) -> QuizBank:
    """Bound COS reads across learners without caching failures or stale keys indefinitely."""
    key = quiz_key(object_key)
    transcript = load_transcript(object_key, duration_ms)
    if not transcript:
        raise ValueError("Missing transcript")
    raw = get_object_bytes(key, max_bytes=MAX_QUIZ_BYTES + 1, raise_on_error=True)
    if not raw or len(raw) > MAX_QUIZ_BYTES:
        raise ValueError("Missing or oversized lesson quiz")
    bank = QuizBank.model_validate_json(raw)
    bank.check_source(lesson_id, transcript)
    return bank


def load_quiz(lesson_id: str, object_key: str, duration_ms: int) -> QuizBank:
    """Run off the event loop, outside a database transaction."""
    return _read_bank(lesson_id, object_key, duration_ms, int(monotonic() // 60))
