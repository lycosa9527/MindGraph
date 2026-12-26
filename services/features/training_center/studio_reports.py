"""Aggregate learning progress against the published catalog in this environment."""

from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, load_only

from models.domain.auth import User
from models.domain.training_center import (
    DEFAULT_WATCH_PERCENT,
    SETTINGS_ID,
    STATUS_PUBLISHED,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterSettings,
    TrainingCenterWatch,
)
from services.features.training_center.coverage import LessonRequirement
from services.features.training_center.shared_catalog import ensure_shared_catalog
from services.features.training_center.zgq_outline import lesson_fields
from utils.auth.role_constants import SCHOOL_ADMIN_ROLES, TEACHER_ROLES
from utils.auth.roles import is_superadmin


class LessonReport(BaseModel):
    """One published lesson, with no learner details."""

    id: str
    title: str
    completed: int = 0


class CourseReport(BaseModel):
    """Participation is based on credited viewing, not enrollment."""

    id: str
    title: str
    participants: int = 0
    completed: int = 0
    lessons: list[LessonReport] = Field(default_factory=list)


_LessonIndex = dict[str, tuple[CourseReport, LessonReport, LessonRequirement]]


async def _count_watches(db: AsyncSession, lessons: _LessonIndex) -> None:
    """Stream one learner at a time; each (user, lesson) is a unique watch row."""
    query = (
        select(TrainingCenterWatch, User)
        .join(User, TrainingCenterWatch.user_id == User.id)
        .options(defer(TrainingCenterWatch.quiz_attempt), load_only(User.id, User.role, User.phone))
        .where(
            TrainingCenterWatch.lesson_id.in_(lessons.keys()),
            User.role.in_(TEACHER_ROLES | SCHOOL_ADMIN_ROLES),
        )
        .order_by(TrainingCenterWatch.user_id)
        .execution_options(yield_per=500)
    )
    current_user = None
    done: dict[str, int] = {}
    async for watch, user in await db.stream(query):
        # A teacher or school admin may also be an environment-configured author.
        if is_superadmin(user):
            continue
        if current_user != watch.user_id:
            current_user = watch.user_id
            done.clear()
        course, lesson, rule = lessons[watch.lesson_id]
        clock = rule.clock(watch)
        if clock.credited_ms <= 0:
            continue
        if course.id not in done:
            course.participants += 1
            done[course.id] = 0
        if rule.video_complete(clock) and rule.quiz_satisfied(watch):
            lesson.completed += 1
            done[course.id] += 1
            if done[course.id] == len(course.lessons):
                course.completed += 1


async def course_reports(db: AsyncSession) -> list[CourseReport]:
    """Refresh the catalog as in the player, then count only this deployment's watches."""
    await ensure_shared_catalog(db)
    settings = await db.get(TrainingCenterSettings, SETTINGS_ID)
    percent = settings.watch_percent if settings else DEFAULT_WATCH_PERCENT
    query = (
        select(TrainingCenterCourse, TrainingCenterLesson)
        .outerjoin(
            TrainingCenterLesson,
            and_(
                TrainingCenterLesson.course_id == TrainingCenterCourse.id,
                TrainingCenterLesson.status == STATUS_PUBLISHED,
            ),
        )
        .where(TrainingCenterCourse.status == STATUS_PUBLISHED)
        .order_by(
            TrainingCenterCourse.sort_order,
            TrainingCenterCourse.title,
            TrainingCenterCourse.id,
            TrainingCenterLesson.sort_order,
            TrainingCenterLesson.title,
            TrainingCenterLesson.id,
        )
    )
    courses: dict[str, CourseReport] = {}
    lessons: _LessonIndex = {}
    order: dict[str, int] = {}
    for course, lesson in await db.execute(query):
        if course.id not in courses:
            courses[course.id] = CourseReport(id=course.id, title=course.title)
        if lesson is None:
            continue
        report = courses[course.id]
        fields = lesson_fields(course, lesson)
        item = LessonReport(id=lesson.id, title=fields["title"])
        report.lessons.append(item)
        order[item.id] = fields["sort_order"]
        lessons[item.id] = (report, item, LessonRequirement.from_fields(fields, percent))
    if lessons:
        for report in courses.values():
            report.lessons.sort(key=lambda item: order[item.id])
        await _count_watches(db, lessons)
    return list(courses.values())
