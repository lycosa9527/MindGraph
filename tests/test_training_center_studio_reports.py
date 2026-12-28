"""Offline HTTP tests for the author-only, aggregate course report."""

from collections.abc import AsyncIterator
from contextlib import nullcontext
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Base, User
from models.domain.training_center import (
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterSettings,
    TrainingCenterWatch,
)
from routers.api import training_center_routes as center
from routers.api import training_center_studio as studio
from services.features.training_center import shared_catalog
from utils.auth import env_superadmin

_URL = "/api/certification/courses/studio/reports"


@pytest_asyncio.fixture(name="db")
async def _database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    monkeypatch.setattr(env_superadmin, "ADMIN_USER_IDS", {8})
    monkeypatch.setattr(env_superadmin, "ADMIN_PHONES", ["author-phone"])
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        driver = conn.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("training_center_")]
        Base.metadata.create_all(conn, tables=tables)
        conn.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, role TEXT, phone TEXT)")
        conn.exec_driver_sql(
            "INSERT INTO users VALUES (?, ?, ?)",
            [
                (1, "teacher", "private-phone"),
                (2, "school_admin", None),
                (3, "user", None),
                (4, "manager", None),
                (5, "expert", None),
                (6, "superadmin", None),
                (7, "admin", None),
                (8, "teacher", None),
                (9, "school_admin", "author-phone"),
                (10, "student", None),
            ],
        )
    async with AsyncSession(expire_on_commit=False) as session:
        session.sync_session.bind = engine
        yield session
    engine.dispose()


@pytest.fixture(name="actor")
def _actor() -> User:
    return User(id=5, role="expert")


@pytest_asyncio.fixture(name="api")
async def _api(db: AsyncSession, actor: User, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    app = FastAPI()
    app.include_router(center.router, prefix="/api/certification/courses")
    app.dependency_overrides[studio.get_current_user] = lambda: actor
    monkeypatch.setattr(center, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(studio, "system_rls_session", lambda: nullcontext(db))
    monkeypatch.setattr(shared_catalog, "load_shared_catalog", shared_catalog.empty_shared_catalog)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


def _lesson(course: str, key: str, *, shared: bool = False, status: str = "published") -> TrainingCenterLesson:
    return TrainingCenterLesson(
        id=key, title=key, course_id=course, duration_ms=10000, object_key="private" if shared else None, status=status
    )


def _watch(user: int, lesson: str, credit: int, score: int | None = None) -> TrainingCenterWatch:
    return TrainingCenterWatch(
        user_id=user, lesson_id=lesson, credited_ms=credit, max_position_ms=credit, quiz_score=score
    )


@pytest.mark.asyncio
async def test_report_access_and_empty_catalog(api: AsyncClient, actor: User, db: AsyncSession) -> None:
    """The parent gate applies, and draft courses never appear in an empty report."""
    db.add(TrainingCenterCourse(id="draft", title="Draft"))
    db.add(_lesson("draft", "hidden"))
    db.add(_watch(1, "hidden", 10000))
    await db.commit()
    for role in ("teacher", "school_admin"):
        actor.role = role
        assert (await api.get(_URL)).status_code == 403
    for role in ("expert", "superadmin"):
        actor.role = role
        response = await api.get(_URL)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        assert response.json() == {"courses": []}


@pytest.mark.asyncio
async def test_report_refreshes_retired_courses(
    api: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A direct report refresh cannot rely on a prior visit to the course editor."""
    db.add(TrainingCenterCourse(id="retired", title="Retired", status="published"))
    db.add(_lesson("retired", "video", shared=True))
    await db.commit()
    monkeypatch.setattr(shared_catalog, "load_shared_catalog", lambda: {"updated_at": "later", "courses": []})
    assert (await api.get(_URL)).json() == {"courses": []}


@pytest.mark.asyncio
async def test_report_uses_current_rules_and_only_learner_credit(api: AsyncClient, db: AsyncSession) -> None:
    """Counts are per course and lesson, including legacy roles but no author activity."""
    settings = TrainingCenterSettings(certificate_title="Test", issuer_name="Test", watch_percent=80)
    db.add_all(
        [
            settings,
            TrainingCenterCourse(id="a", title="A", status="published", sort_order=2),
            TrainingCenterCourse(id="b", title="B", status="published", sort_order=1),
            TrainingCenterCourse(id="c", title="C", status="published", sort_order=3),
            _lesson("a", "video"),
            _lesson("a", "quiz", shared=True),
            _lesson("a", "draft", status="draft"),
            _lesson("b", "other"),
            _lesson("b", "unwatched"),
            _watch(1, "video", 8000),
            _watch(1, "quiz", 9500, 0),
            _watch(1, "other", 10000),
            _watch(2, "video", 7999),
            _watch(2, "quiz", 10000, 12),
            _watch(3, "quiz", 10000),
            _watch(3, "video", 9000),
            _watch(4, "video", 0),
            _watch(4, "draft", 10000),
            _watch(4, "other", 1),
        ]
    )
    for user in range(5, 11):
        db.add_all([_watch(user, "video", 10000), _watch(user, "quiz", 10000, 20)])
    await db.flush()
    # The published cut changed: raw credit alone no longer proves 95% coverage.
    watch = await db.get(TrainingCenterWatch, (2, "quiz"))
    assert watch is not None
    watch.watched_ranges = [[501, 11000]]
    await db.commit()
    response = await api.get(_URL)
    assert response.json() == {
        "courses": [
            {
                "id": "b",
                "title": "B",
                "participants": 2,
                "completed": 0,
                "lessons": [
                    {"id": "other", "title": "other", "completed": 1},
                    {"id": "unwatched", "title": "unwatched", "completed": 0},
                ],
            },
            {
                "id": "a",
                "title": "A",
                "participants": 3,
                "completed": 1,
                "lessons": [
                    {"id": "quiz", "title": "quiz", "completed": 1},
                    {"id": "video", "title": "video", "completed": 2},
                ],
            },
            {"id": "c", "title": "C", "participants": 0, "completed": 0, "lessons": []},
        ]
    }
    settings.watch_percent = 90
    await db.commit()
    updated = (await api.get(_URL)).json()["courses"][1]
    assert updated["completed"] == 0
    assert updated["lessons"][1]["completed"] == 1
