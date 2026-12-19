"""Exercise the PUT's real conditional UPDATE against an isolated in-memory table."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select, text, update

from models.domain.diagrams import Diagram
from models.requests.requests_diagram import DiagramUpdateRequest
from routers.api import diagrams, diagrams_workshop_save


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["active", "expired", "failed_close", "concurrent_save", "available"])
async def test_put_serializes_with_workshop_and_ordinary_saves(monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    """A stale read must not authorize a PUT over a workshop, its last edit or a competing PUT."""
    revision = datetime(2025, 1, 1, tzinfo=UTC)
    original = {"topic": "cached"}
    final = {"topic": "newer"}
    proposed = {"topic": "ordinary PUT"}
    existing = {
        "id": "d",
        "user_id": 7,
        "title": "Diagram",
        "diagram_type": "tree_map",
        "spec": original,
        "updated_at": revision.isoformat(),
    }
    cache = AsyncMock()
    cache.get_diagram.return_value = existing
    manager = AsyncMock()
    manager.get_active_online_collab_code_for_diagram.return_value = None
    monkeypatch.setattr(diagrams, "get_rate_limit_identifier", MagicMock())
    monkeypatch.setattr(diagrams, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(diagrams, "get_diagram_cache", lambda: cache)
    monkeypatch.setattr(diagrams, "get_online_collab_manager", lambda: manager)
    monkeypatch.setattr(diagrams, "spec_write_owner_id", AsyncMock(return_value=(7, "")))
    monkeypatch.setattr(diagrams, "assert_homework_diagram_writable", AsyncMock())
    monkeypatch.setattr(diagrams, "grantee_user_ids", AsyncMock(return_value=[]))
    monkeypatch.setattr(diagrams, "log_diagram_edit", AsyncMock())
    monkeypatch.setattr(diagrams_workshop_save, "get_diagram_cache", lambda: cache)
    monkeypatch.setattr(diagrams_workshop_save, "get_async_redis", MagicMock())
    request, user = MagicMock(headers={}), MagicMock(id=7, organization_id=None)
    req = DiagramUpdateRequest.model_validate({"spec": proposed})

    with create_engine("sqlite://").connect() as conn:
        conn.execute(
            text(
                "CREATE TABLE diagrams (id TEXT, user_id INTEGER, is_deleted BOOLEAN, title TEXT, "
                "thumbnail TEXT, spec TEXT, workshop_code TEXT, workshop_expires_at DATETIME, updated_at DATETIME)"
            )
        )
        conn.execute(text("INSERT INTO diagrams (id, user_id, is_deleted) VALUES ('d', 7, 0)"))
        code = "ABC-234" if state in {"active", "expired", "failed_close"} else None
        expires = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=1 if state == "active" else -1)
        conn.execute(
            update(Diagram).values(
                spec=final if state == "concurrent_save" else original,
                workshop_code=code,
                workshop_expires_at=expires,
                updated_at=revision.replace(tzinfo=None) + timedelta(seconds=int(state == "concurrent_save")),
            )
        )
        conn.commit()
        db = AsyncMock()
        db.scalar.side_effect = conn.scalar
        db.execute.side_effect = conn.execute
        db.commit.side_effect = conn.commit
        monkeypatch.setattr(diagrams_workshop_save, "user_rls_session", MagicMock(return_value=nullcontext(db)))

        async def close(*_args) -> bool:
            if state == "failed_close":
                return False
            conn.execute(update(Diagram).values(spec=final, workshop_code=None))
            conn.commit()
            return True

        stop = AsyncMock(side_effect=close)
        monkeypatch.setattr(diagrams_workshop_save, "close_workshop", stop)
        if state == "available":
            saved = await diagrams.update_diagram("d", req, request, user, db)
            assert saved.spec == proposed
            db.commit.assert_awaited_once()
            # A second PUT using the same cached revision loses the comparison.
            req = DiagramUpdateRequest.model_validate({"spec": original, "if_updated_at": revision})
        with pytest.raises(HTTPException) as conflict:
            await diagrams.update_diagram("d", req, request, user, db)
        assert conflict.value.status_code == 409
        if state in {"expired", "failed_close"}:
            stop.assert_awaited_once()
            assert stop.await_args_list[0].args[2:] == ("d", code, 7, "expired")
        else:
            stop.assert_not_awaited()
        expected = {"available": proposed, "expired": final, "concurrent_save": final}.get(state, original)
        assert conn.scalar(select(Diagram.spec)) == expected
        cache.invalidate_diagram_for_owner_and_grantees.assert_awaited_with(7, "d")
        cache.save_diagram.assert_not_awaited()
