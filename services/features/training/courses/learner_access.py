"""Published courses any signed-in user may watch outside a class.

A required tutorial (mandatory or always-play slides) and a course linked from the
avatar menu are shown to ordinary users, so their media must be readable by them too.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from models.domain.training import TrainingCourse
from models.domain.user_dropdown import UserDropdownItem
from utils.db.session_open import system_rls_session


def published_flag(flag: str) -> ColumnElement[bool]:
    """A published slide carries this flag."""
    return TrainingCourse.published["steps"].contains([{"payload": {flag: True}}])


def published_media(media_id: str) -> ColumnElement[bool]:
    """A published slide plays this library video."""
    return TrainingCourse.published["steps"].contains([{"payload": {"vod_media_id": media_id}}])


def learner_course() -> ColumnElement[bool]:
    """Published, and either required of everyone or linked from the avatar menu."""
    linked = select(UserDropdownItem.id).where(UserDropdownItem.course_id == TrainingCourse.id).exists()
    return TrainingCourse.published.isnot(None) & or_(
        published_flag("mandatory"),
        published_flag("always_play"),
        linked,
    )


async def is_learner_course(db: AsyncSession, course_id: str) -> bool:
    """True when every signed-in user may watch this course."""
    found = await db.scalar(select(TrainingCourse.id).where(TrainingCourse.id == course_id, learner_course()).limit(1))
    return found is not None


async def learner_may_read(course_id: str) -> bool:
    """Media of a course every user may watch is readable by every signed-in user."""
    async with system_rls_session() as db:
        return await is_learner_course(db, course_id)


async def learner_course_plays(db: AsyncSession, media_id: str) -> bool:
    """True when a course every user may watch plays this library video."""
    found = await db.scalar(select(TrainingCourse.id).where(learner_course(), published_media(media_id)).limit(1))
    return found is not None
