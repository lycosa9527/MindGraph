"""Offline checks for request transactions, shared library reads and seminar pool use."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.diagrams import Diagram
from models.domain.learning_space import ASSIGNMENT_STATUS_ACTIVE, LearningAssignment, LearningSubmission
from routers.features.showcase import routes_actions
from services.features.mindmate_seminar import manager
from services.learning_space import assignments
from services.redis.cache import _redis_diagram_list, redis_diagram_cache
from utils.db.rls_context import RlsContext, bind_session_rls_context

pytestmark = pytest.mark.asyncio
_POST = "12345678-1234-1234-1234-123456789abc"
_USER_CTX = RlsContext.for_celery_user(7, 3)


def _session() -> MagicMock:
    db = MagicMock(spec=AsyncSession)
    db.info = {}
    db.sync_session = MagicMock(info=db.info)
    bind_session_rls_context(db, _USER_CTX)
    return db


@pytest.mark.parametrize("removed_id", [None, 10])
async def test_like_and_counter_commit_once_under_separate_scopes(removed_id: int | None) -> None:
    """Post lock and counter use system RLS; the like itself uses the actor's RLS."""
    db = _session()
    events = []

    async def scalar(stmt):
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        if sql.startswith("SELECT"):
            assert "FOR NO KEY UPDATE" in sql
            assert db.info["rls_context"] == RlsContext.system_bootstrap()
            events.append("lock")
            return _POST
        assert sql.startswith("DELETE FROM case_square_post_likes")
        assert db.info["rls_context"] == _USER_CTX
        events.append("delete")
        return removed_id

    async def execute(stmt, *_args):
        sql = str(stmt)
        if sql.startswith("INSERT"):
            assert db.info["rls_context"] == _USER_CTX
            events.append("insert")
        if sql.startswith("UPDATE"):
            assert db.info["rls_context"] == RlsContext.system_bootstrap()
            assert (1 if removed_id is None else -1) in stmt.compile().params.values()
            events.append("counter")
        result = MagicMock()
        result.scalar_one_or_none.return_value = 12
        return result

    db.scalar.side_effect = scalar
    db.execute.side_effect = execute
    db.commit.side_effect = lambda: events.append("commit")
    with (
        patch.object(routes_actions.showcase_cache, "invalidate_post", side_effect=lambda _: events.append("evict")),
        patch.object(routes_actions, "schedule_module_activity"),
    ):
        response = await routes_actions.toggle_like(_POST, User(id=7), db)
    assert response == {"liked": removed_id is None, "likes_count": 12}
    assert events == ["lock", "delete", *(["insert"] if removed_id is None else []), "counter", "commit", "evict"]
    assert db.info["rls_context"] == _USER_CTX


async def test_failed_counter_rolls_back_like_without_invalidation() -> None:
    """A failed post update must leave no committed engagement or Redis side effect."""
    db = _session()
    db.scalar.side_effect = [_POST, None]

    async def fail_update(stmt, *_args):
        if str(stmt).startswith("UPDATE"):
            raise SQLAlchemyError("update failed")

    db.execute.side_effect = fail_update
    with (
        patch.object(routes_actions.showcase_cache, "invalidate_post") as invalidate,
        patch.object(routes_actions, "schedule_module_activity") as activity,
        pytest.raises(SQLAlchemyError, match="update failed"),
    ):
        await routes_actions.toggle_like(_POST, User(id=7), db)
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
    assert db.info["rls_context"] == _USER_CTX
    invalidate.assert_not_called()
    activity.assert_not_called()


def _assignment() -> LearningAssignment:
    return LearningAssignment(
        id=2,
        title="Homework",
        organization_id=3,
        created_by=5,
        template_diagram_id="template",
        ai_permissions={"template_role": "none"},
        status=ASSIGNMENT_STATUS_ACTIVE,
    )


@pytest.mark.parametrize("already_exists", [False, True])
async def test_losing_opener_reuses_winner_before_diagram_creation(already_exists: bool) -> None:
    """Both a new submission and a previously empty slot can race."""
    db = _session()
    first, locked = MagicMock(), MagicMock()
    first.scalar_one_or_none.return_value = LearningSubmission(id=4) if already_exists else None
    winner = LearningSubmission(id=4, diagram_id="winner")
    locked.scalar_one.return_value = winner
    db.execute.side_effect = [first, locked] if already_exists else [first, MagicMock(), locked]
    cache = AsyncMock()
    cache.get_diagram.return_value = None
    with (
        patch.object(assignments, "get_diagram_cache", return_value=cache),
        patch.object(assignments, "max_diagrams_for_user_id") as quota,
    ):
        result = await assignments.get_or_create_submission(db, _assignment(), User(id=7), organization_id=3)
    assert result is winner
    statements = [call.args[0] for call in db.execute.await_args_list]
    if not already_exists:
        assert "ON CONFLICT (assignment_id, student_user_id) DO NOTHING" in str(statements[1])
    assert "FOR UPDATE" in str(statements[-1])
    assert statements[-1].get_execution_options()["populate_existing"]
    quota.assert_not_called()
    db.add.assert_not_called()
    cache.save_diagram.assert_not_called()
    cache.invalidate_user_list.assert_not_called()


@pytest.mark.parametrize("failure", ["quota", "commit", None])
async def test_diagram_and_submission_share_transaction(failure: str | None) -> None:
    """A failed quota check or commit must discard the claim and never publish the diagram."""
    db = _session()
    first, locked = MagicMock(), MagicMock()
    first.scalar_one_or_none.return_value = None
    submission = LearningSubmission(id=4, status="draft")
    locked.scalar_one.return_value = submission
    db.execute.side_effect = [first, MagicMock(), locked]
    if failure == "commit":
        db.commit.side_effect = SQLAlchemyError("commit failed")
    cache = AsyncMock()
    cache.get_diagram.return_value = None
    cache.invalidate_user_list.side_effect = lambda _: db.commit.assert_awaited_once()
    reservation = (None, "quota") if failure == "quota" else ("diagram", None)
    with (
        patch.object(assignments, "get_diagram_cache", return_value=cache),
        patch.object(assignments, "max_diagrams_for_user_id", return_value=20),
        patch.object(assignments, "_reserve_diagram_id", return_value=reservation) as reserve,
    ):
        opening = assignments.get_or_create_submission(db, _assignment(), User(id=7), organization_id=3)
        if failure:
            with pytest.raises(HTTPException) as error:
                await opening
            assert error.value.status_code == (400 if failure == "quota" else 500)
            db.rollback.assert_awaited_once()
            cache.invalidate_user_list.assert_not_awaited()
        else:
            assert await opening is submission
            cache.invalidate_user_list.assert_awaited_once_with(7)
    reserve.assert_awaited_once_with(db, 7, 20)
    cache.save_diagram.assert_not_awaited()
    if failure != "quota":
        diagram = db.add.call_args.args[0]
        assert isinstance(diagram, Diagram)
        assert diagram.id == submission.diagram_id == "diagram"
        assert diagram.user_id == 7


@pytest.mark.parametrize("fail_grants", [True, False])
async def test_failed_share_query_skips_cache_fill(fail_grants: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """Failure of either share query invalidates the whole database read."""
    monkeypatch.setenv("CACHE_STAMPEDE_LOCK", "false")
    db = _session()
    owned = MagicMock()
    owned.all.return_value = [MagicMock(id="owned")]
    failure = SQLAlchemyError("share read failed")
    db.execute.side_effect = [owned, failure] if fail_grants else [owned, MagicMock(), failure]
    session = AsyncMock()
    session.__aenter__.return_value = db
    cache = redis_diagram_cache.RedisDiagramCache()
    with (
        patch.object(_redis_diagram_list, "user_rls_session", return_value=session),
        patch.object(cache, "_redis_client", return_value=MagicMock()),
        patch.object(redis_diagram_cache, "read_cached_list", return_value=None),
        patch.object(redis_diagram_cache, "cache_generation", return_value="gen"),
        patch.object(redis_diagram_cache, "fill_list_cache") as fill,
    ):
        listed = await cache.list_diagrams(7, max_per_user=20)
    assert db.execute.await_count == (2 if fail_grants else 3)
    fill.assert_not_awaited()
    assert listed["total"] == 1


async def test_start_releases_user_session_before_system_count() -> None:
    """The org cap check must work with only one available database connection."""
    user, system = _session(), _session()
    user.execute.return_value = MagicMock()
    user.execute.return_value.scalar_one_or_none.return_value = User(id=7, name="Host", organization_id=3)
    system.execute.return_value = MagicMock()
    system.execute.return_value.scalar_one.return_value = manager.MINDMATE_COLLAB_MAX_ORG_CONCURRENT_SESSIONS
    active = []

    @asynccontextmanager
    async def checkout(db):
        assert not active
        active.append(db)
        try:
            yield db
        finally:
            active.pop()

    with (
        patch.object(manager, "user_rls_session", side_effect=lambda _: checkout(user)),
        patch.object(manager, "system_rls_session", side_effect=lambda: checkout(system)),
        patch.object(manager, "get_async_redis", return_value=MagicMock()),
        patch.object(manager, "acquire_nx_lock", return_value=True),
        patch.object(manager, "release_nx_lock"),
    ):
        payload, error = await manager.MindmateSeminarManager().start_session(7)
    assert payload is None and error and "concurrent seminar rooms" in error


@pytest.mark.parametrize("ended", [False, True])
async def test_stop_releases_session_before_leader_lookup(ended: bool) -> None:
    """Both live and idempotent stops check leadership outside the read session."""
    context = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = MagicMock(owner_user_id=2, ended_at=1 if ended else None)
    context.__aenter__.return_value.execute.return_value = result

    async def leader(*_args):
        context.__aexit__.assert_awaited_once()
        return False

    with (
        patch.object(manager, "system_rls_session", return_value=context),
        patch.object(manager, "actor_is_seminar_leader", side_effect=leader) as check,
    ):
        assert not await manager.MindmateSeminarManager().stop_session("room", 7)
    check.assert_awaited_once_with("room", 2, 7)
