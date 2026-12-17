"""Private COS paths shared by the course readers and offline publishers."""

from uuid import UUID

SHARED_PREFIX = "shared/training-center/"
LESSONS_PREFIX = f"{SHARED_PREFIX}lessons/"


def course_prefix(course_id: str) -> str:
    """Use an immutable course UUID, never the editable title or a local filename."""
    if str(UUID(course_id)) != course_id:
        raise ValueError("Expected a canonical course UUID")
    return f"{LESSONS_PREFIX}{course_id}/"


def _safe_name(name: str) -> bool:
    return bool(name and name.isprintable() and not any(char in name for char in "/\\?#%"))


def lesson_key(course_id: str, filename: str) -> str:
    """Validate the basename before deriving any media, HLS or study paths."""
    key = course_prefix(course_id) + filename
    stem = filename.removesuffix(".mp4")
    if (
        len(key) > 240
        or stem == filename
        or not _safe_name(stem)
        or stem in {".", "..", "covers", "asr-audio", "lesson-summaries.json"}
    ):
        raise ValueError("Invalid lesson filename")
    return key


def media_course_id(key: str) -> str | None:
    """Extract an owner only from a well-formed course-scoped MP4 path."""
    owner, _, name = key.removeprefix(LESSONS_PREFIX).partition("/")
    try:
        return owner if key == lesson_key(owner, name) else None
    except ValueError:
        return None


def cover_key_allowed(key: str, course_id: str | None = None) -> bool:
    """A cover must live in the owning course's covers directory."""
    if len(key) > 240 or not key.endswith((".jpg", ".png", ".webp")):
        return False
    owner, _, name = key.removeprefix(LESSONS_PREFIX).partition("/covers/")
    if not _safe_name(name) or (course_id is not None and course_id != owner):
        return False
    try:
        prefix = course_prefix(owner)
    except ValueError:
        return False
    return key == f"{prefix}covers/{name}"
