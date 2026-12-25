"""Read-only author media inventory for catalog lessons, including offline imports."""

from typing import TypedDict

from services.features.training_center.course_storage import course_prefix
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.quiz_bank import quiz_key
from services.features.training_center.shared_catalog import SharedLesson, load_shared_catalog
from services.features.training_center.study_maps import map_key
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, COS_SDK_ERRORS
from services.utils.tencent_cos_client import COS_BUCKET, get_cos_client


class LessonAssets(TypedDict):
    """File presence only. Playback and study readers still validate the contents."""

    id: str
    captions: bool
    quiz: bool
    mindmap: bool


def catalog_lesson(lesson_id: str) -> SharedLesson:
    """Resolve a current catalog entry, never a retired mirror or a client-supplied key."""
    catalog = load_shared_catalog()
    for course in catalog["courses"]:
        for lesson in course["lessons"]:
            if lesson["id"] == lesson_id:
                return lesson
    raise TrainingCenterError("catalog_unavailable" if catalog.get("partial") else "not_found")


def _course_files(course_id: str) -> set[str]:
    """Use a shallow listing, not one HEAD per asset or a scan of HLS segments."""
    client = get_cos_client()
    if client is None:
        raise TrainingCenterError("catalog_unavailable")
    prefix = course_prefix(course_id)
    files: set[str] = set()
    marker = ""
    try:
        while True:
            page = client.list_objects(Bucket=COS_BUCKET, Prefix=prefix, Delimiter="/", Marker=marker, MaxKeys=1000)
            files.update(row["Key"] for row in page.get("Contents", []) if int(row["Size"]) > 0)
            if str(page.get("IsTruncated", "false")).lower() != "true":
                return files
            following = page.get("NextMarker")
            if not following or following <= marker:
                raise TrainingCenterError("catalog_unavailable")
            marker = following
    except (*BACKGROUND_INFRA_ERRORS, *COS_SDK_ERRORS, KeyError, ValueError, TypeError) as exc:
        raise TrainingCenterError("catalog_unavailable") from exc


def course_assets(course_id: str) -> list[LessonAssets]:
    """Expose only lesson IDs and sidecar presence, not filenames, links or answers."""
    catalog = load_shared_catalog()
    course = next((row for row in catalog["courses"] if row["id"] == course_id), None)
    if not course:
        raise TrainingCenterError("catalog_unavailable" if catalog.get("partial") else "not_found")
    files = _course_files(course["id"])
    assets: list[LessonAssets] = []
    for lesson in course["lessons"]:
        key = lesson["object_key"]
        assets.append(
            LessonAssets(
                id=lesson["id"],
                captions=f"{key[:-4]}.md" in files,
                quiz=quiz_key(key) in files,
                mindmap=map_key(key) in files,
            )
        )
    return assets
