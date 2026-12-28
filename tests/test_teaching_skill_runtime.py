"""Per-account skill environment values and MCP connectors."""

import io
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api import interactive_pages, router
from services.features import teaching_mcp_connector as connector
from services.features import teaching_workspace as storage
from services.features.teaching_mcp_connector import validated_connector_url
from services.features.teaching_skill_env import required_skill_env
from utils.auth import get_current_user

_SKILL = "ba5db116-8534-4890-b980-0d8835b35e27"
_CONNECTOR = "0f1e2d3c-4b5a-4789-8abc-def012345678"
_BUNDLE = {"name": "Deck", "skill": {"name": "Deck", "guidance": "Use cards.", "styles": []}}
_REQUEST = {
    "title": "水的沸点",
    "outline": "标准大气压下，水的沸点为 100 °C。",
    "language": "zh",
    "skill": "",
    "instruction": "",
}


def _zip(skill_md: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("SKILL.md", skill_md)
    return buffer.getvalue()


@pytest.fixture(name="client")
def fixture_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Keep workspace files inside the test directory and seal with a fixed secret."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "workspace")
    monkeypatch.setattr("routers.api.teaching_workspace.check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr("routers.api.teaching_workspace.warm_skill_cache", Mock())
    monkeypatch.setattr(
        "services.features.teaching_workspace_secret.get_jwt_secret",
        Mock(return_value="teaching-workspace-test-secret"),
    )
    monkeypatch.setattr(
        "services.features.teaching_workspace_secret.get_jwt_secret_previous",
        Mock(return_value=None),
    )
    app = FastAPI()
    app.include_router(router)
    db = AsyncMock()

    def override_db() -> AsyncMock:
        return db

    def override_user() -> SimpleNamespace:
        return SimpleNamespace(id=42, organization_id=7)

    app.dependency_overrides[get_async_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    return TestClient(app)


def test_required_skill_env_reads_declared_and_named_keys() -> None:
    """OpenClaw metadata and obvious API key names are both collected."""
    text = """---
name: image-lab
metadata:
  openclaw:
    requires:
      env:
        - GEMINI_API_KEY
    primaryEnv: GEMINI_API_KEY
---
Use OPENAI_API_KEY only when the teacher asks.
"""
    assert required_skill_env(text) == ["GEMINI_API_KEY", "OPENAI_API_KEY"]
    assert not required_skill_env("No credentials here.")
    assert not required_skill_env("---\nformats:\n  - PDF\n  - HTML\n---\n")


def test_connector_url_rejects_private_targets() -> None:
    """Connectors must be public HTTPS MCP endpoints."""
    assert validated_connector_url("https://mcp.example.com/api") == "https://mcp.example.com/api"
    assert validated_connector_url("http://mcp.example.com/api") == ""
    assert validated_connector_url("https://127.0.0.1/mcp") == ""
    assert validated_connector_url("https://localhost/mcp") == ""


def test_skill_env_is_sealed_and_private(client: TestClient, tmp_path: Path) -> None:
    """Saved values stay encrypted on disk and never come back in the API."""
    saved = client.put("/api/teaching-workspace/skill-env", json={"values": {"GEMINI_API_KEY": "secret-key"}})
    assert saved.status_code == 200
    assert saved.json() == {"saved": ["GEMINI_API_KEY"]}
    listed = client.get("/api/teaching-workspace/skill-env")
    assert listed.json() == {"saved": ["GEMINI_API_KEY"]}
    blob = (tmp_path / "workspace" / "42" / "secrets" / "env.sealed").read_bytes()
    assert b"secret-key" not in blob
    assert b"mgws1." in blob


def test_needed_skill_env_blocks_generation_until_saved(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A skill that names an API key pauses generation until the teacher saves it."""
    assert client.put(f"/api/teaching-workspace/skills/{_SKILL}", json=_BUNDLE).status_code == 200
    stored = client.put(
        f"/api/teaching-workspace/skills/{_SKILL}/package",
        files={"file": ("skill.zip", _zip("# Deck\nUse GEMINI_API_KEY.\n"), "application/zip")},
    )
    assert stored.status_code == 204
    needed = client.get(f"/api/teaching-workspace/skill-env/needed?skill_ids={_SKILL}")
    assert needed.json()["missing"] == ["GEMINI_API_KEY"]
    chat = AsyncMock()
    monkeypatch.setattr(interactive_pages, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(interactive_pages.llm_service, "chat_raw", chat)
    blocked = client.post("/api/teaching-workspace/page", json={**_REQUEST, "skill_ids": [_SKILL]})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["missing"] == ["GEMINI_API_KEY"]
    chat.assert_not_called()
    client.put("/api/teaching-workspace/skill-env", json={"values": {"GEMINI_API_KEY": "secret-key"}})
    ready = client.get(f"/api/teaching-workspace/skill-env/needed?skill_ids={_SKILL}")
    assert ready.json()["missing"] == []


def test_connector_store_hides_token(client: TestClient) -> None:
    """Connector tokens stay write-only and private to the installing account."""
    saved = client.put(
        f"/api/teaching-workspace/connectors/{_CONNECTOR}",
        json={"name": "Campus MCP", "url": "https://mcp.example.com/api", "token": "tok-secret"},
    )
    assert saved.status_code == 200
    assert saved.json()["has_token"] is True
    assert "tok-secret" not in saved.text
    listed = client.get("/api/teaching-workspace/connectors")
    assert listed.json()["items"][0]["name"] == "Campus MCP"
    assert "tok-secret" not in listed.text
    assert client.delete(f"/api/teaching-workspace/connectors/{_CONNECTOR}").status_code == 204
    assert client.get("/api/teaching-workspace/connectors").json()["total"] == 0


def test_oversized_env_preserves_previous_values(client: TestClient) -> None:
    """Reject an encoded map larger than the read budget before replacing the old record."""
    url = "/api/teaching-workspace/skill-env"
    assert client.put(url, json={"values": {"FIRST": "keep"}}).status_code == 200
    updates = {f"VALUE_{number}": "x" * 4096 for number in range(12)}
    assert client.put(url, json={"values": updates}).status_code == 413
    assert client.get(url).json()["saved"] == ["FIRST"]
    assert client.get(f"{url}/needed?skill_ids=not-a-uuid").status_code == 422


def test_page_agent_routes_connector_arguments(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Distinct remote names that normalize alike must still reach the right MCP method."""
    url = "https://mcp.example.com/api"
    saved = client.put(f"/api/teaching-workspace/connectors/{_CONNECTOR}", json={"name": "Lessons", "url": url})
    assert saved.status_code == 200
    schema = {"type": "object", "properties": {"topic": {"type": "string"}}}
    tools = [{"name": name, "schema": schema} for name in ("find.lesson", "find_lesson")]
    monkeypatch.setattr(interactive_pages, "list_connector_tools", AsyncMock(return_value=tools))
    monkeypatch.setattr(interactive_pages, "check_endpoint_rate_limit", AsyncMock())
    invoke = AsyncMock(return_value="Boiling water")
    monkeypatch.setattr("services.features.interactive_page_agent.call_connector_tool", invoke)
    reads = [
        {"id": name, "function": {"name": name, "arguments": "{}"}}
        for name in ("read_prompt", "read_diagram", "read_skill")
    ]
    lookup = {"name": "connector_0_1_find_lesson", "arguments": '{"topic":"water"}'}
    chat = AsyncMock(
        side_effect=[
            {"tool_calls": reads},
            {"tool_calls": [{"id": "lookup", "function": lookup}]},
            {"content": "<html><body>水</body></html>"},
        ]
    )
    monkeypatch.setattr(interactive_pages.llm_service, "chat_raw", chat)
    response = client.post("/api/teaching-workspace/page", json=_REQUEST)
    assert response.status_code == 200
    invoke.assert_awaited_once_with(url, "", "find_lesson", {"topic": "water"})


@pytest.mark.asyncio
@pytest.mark.parametrize("failed", [False, True])
async def test_connector_call_closes_session_before_return(monkeypatch: pytest.MonkeyPatch, failed: bool) -> None:
    """Both normal and failed MCP tool responses release the session in the calling task."""
    closed = Mock()
    result = SimpleNamespace(content=[SimpleNamespace(text="ok")], is_error=failed)
    session = AsyncMock()
    session.call_tool.return_value = result

    @asynccontextmanager
    async def open_session(_url: str, _headers: dict[str, str]) -> AsyncIterator[AsyncMock]:
        try:
            yield session
        finally:
            closed()

    monkeypatch.setattr(connector, "_with_session", open_session)
    call = connector.call_connector_tool("https://mcp.example.com/api", "", "lookup", {"q": "lesson"})
    if failed:
        with pytest.raises(connector.ConnectorError):
            await call
    else:
        assert await call == "ok"
    closed.assert_called_once()
