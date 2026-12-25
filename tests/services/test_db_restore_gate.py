"""Tests for the live PostgreSQL restore gate."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from services.admin.db_restore_gate import (
    DatabaseRestoreBusy,
    DatabaseRestoreInProgress,
    begin_db_restore,
    db_restore_gate,
    end_db_restore,
    is_db_restore_in_progress,
    raise_if_db_restore_in_progress,
    reset_db_restore_gate_for_tests,
    restore_lock_path,
)
from services.infrastructure.http.db_restore_middleware import (
    db_restore_gate_middleware,
    restore_request_allowed,
)


@pytest.fixture(autouse=True)
def _isolate_restore_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Keep each test on its own lock file and clear process-local state."""
    monkeypatch.setenv("MINDGRAPH_DB_RESTORE_LOCK", str(tmp_path / "db_restore.lock"))
    monkeypatch.setattr(
        "services.admin.db_restore_gate.is_redis_available",
        lambda: False,
    )
    monkeypatch.delenv("REDIS_URL", raising=False)
    reset_db_restore_gate_for_tests()
    yield
    reset_db_restore_gate_for_tests()


def test_restore_gate_round_trip() -> None:
    """Begin publishes the gate; end clears the lock file."""
    assert not is_db_restore_in_progress()
    begin_db_restore()
    try:
        assert is_db_restore_in_progress()
        assert restore_lock_path().is_file()
        with pytest.raises(DatabaseRestoreInProgress):
            raise_if_db_restore_in_progress()
    finally:
        end_db_restore()
    assert not is_db_restore_in_progress()
    assert not restore_lock_path().exists()


def test_restore_gate_nested_hold() -> None:
    """Nested begin/end in one process keeps the gate until the last release."""
    begin_db_restore()
    begin_db_restore()
    assert is_db_restore_in_progress()
    end_db_restore()
    assert is_db_restore_in_progress()
    end_db_restore()
    assert not is_db_restore_in_progress()


def test_restore_gate_context_manager_clears_on_error() -> None:
    """The context manager releases the gate when restore raises."""
    with pytest.raises(RuntimeError, match="boom"):
        with db_restore_gate():
            assert is_db_restore_in_progress()
            raise RuntimeError("boom")
    assert not is_db_restore_in_progress()


def test_restore_gate_sees_foreign_lock_file() -> None:
    """A live lock file from this host pauses workers even without a local hold."""
    payload = {"pid": os.getpid(), "started_at": time.time()}
    restore_lock_path().write_text(json.dumps(payload), encoding="utf-8")
    assert is_db_restore_in_progress()


def test_restore_gate_clears_dead_owner_lock() -> None:
    """A lock whose owner PID is gone is treated as stale and removed."""
    payload = {"pid": 2_147_483_647, "started_at": time.time()}
    restore_lock_path().write_text(json.dumps(payload), encoding="utf-8")
    assert not is_db_restore_in_progress()
    assert not restore_lock_path().exists()


def test_restore_gate_rejects_second_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second restore cannot start while another live owner holds the lock."""
    payload = {"pid": os.getpid() + 1, "started_at": time.time()}
    restore_lock_path().write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(
        "services.admin.db_restore_gate._pid_is_alive",
        lambda pid: True,
    )
    with pytest.raises(DatabaseRestoreBusy):
        begin_db_restore()


def test_restore_request_allowed_paths() -> None:
    """Only the in-flight import, static assets, and OPTIONS skip the 503."""
    assert restore_request_allowed("/api/auth/admin/database/import-dump", "POST")
    assert restore_request_allowed("/assets/app.js", "GET")
    assert restore_request_allowed("/api/diagrams", "OPTIONS")
    assert not restore_request_allowed("/api/mindmate/seminar/unread", "GET")
    assert not restore_request_allowed("/health", "GET")


def test_restore_middleware_returns_503_for_api() -> None:
    """API traffic gets 503 during restore; the import POST still runs."""
    app = FastAPI()
    app.middleware("http")(db_restore_gate_middleware)

    @app.get("/api/mindmate/seminar/unread")
    async def unread() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/api/auth/admin/database/import-dump")
    async def import_dump() -> dict[str, bool]:
        return {"ok": True}

    begin_db_restore()
    try:
        client = TestClient(app)
        blocked = client.get("/api/mindmate/seminar/unread")
        allowed = client.post("/api/auth/admin/database/import-dump")
    finally:
        end_db_restore()

    assert blocked.status_code == 503
    assert blocked.json()["detail"] == "Database restore is in progress"
    assert allowed.status_code == 200
