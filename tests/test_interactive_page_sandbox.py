"""Private skill packages and isolated sandbox execution."""

import asyncio
import io
import os
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.requests.requests_interactive_pages import InteractivePageHtmlRequest
from config.database import get_async_db
from routers.api import interactive_pages, router
from routers.api import teaching_workspace as workspace_routes
from services.features import interactive_page_sandbox as sandbox
from services.features import teaching_workspace as storage
from services.features.interactive_page_sandbox import (
    SandboxError,
    UserSandbox,
    npm_registry,
    pypi_index,
    run_isolated,
    sandbox_available,
)
from services.features.teaching_skill_package import (
    SkillPackageError,
    inspect_skill_package,
    package_scripts,
)
from utils.auth import get_current_user

_SKILL = "ba5db116-8534-4890-b980-0d8835b35e27"
_BUNDLE = {"name": "Deck", "skill": {"name": "Deck", "guidance": "Use cards.", "styles": []}}
_REQUEST = {
    "title": "水的沸点",
    "outline": "标准大气压下，水的沸点为 100 °C。",
    "language": "zh",
    "skill": "",
    "instruction": "",
}


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


@pytest.fixture(name="api")
def fixture_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """Keep workspace files and sandbox caches inside the test directory."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "workspace")
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    monkeypatch.setattr(workspace_routes, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(workspace_routes, "warm_skill_cache", Mock(return_value=True))
    app = FastAPI()
    app.include_router(router)
    db = AsyncMock()
    app.dependency_overrides[get_async_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, organization_id=7)
    return app


@pytest.fixture(name="client")
def fixture_client(api: FastAPI) -> TestClient:
    """Signed-in teacher for package storage checks."""
    return TestClient(api)


def test_package_rejects_zip_slip_and_keeps_scripts() -> None:
    """Unsafe paths fail closed. Scripts and manifests stay available to the sandbox."""
    with pytest.raises(SkillPackageError):
        inspect_skill_package(_zip({"../.env": b"SECRET=1"}))
    files = inspect_skill_package(
        _zip(
            {
                "SKILL.md": b"# Deck",
                "scripts/build.py": b"print(1)\n",
                "package.json": b'{"name":"deck"}',
                "viewport-base.css": b"body{}\n",
                "references/scenario-routing.md": b"scene\n",
            }
        )
    )
    assert "scripts/build.py" in files
    assert "viewport-base.css" in files
    assert "references/scenario-routing.md" in files
    assert package_scripts(files) == ["scripts/build.py"]
    mixed = inspect_skill_package(
        _zip(
            {
                "SKILL.md": b"# Deck",
                "scripts/build.py": b"print(1)\n",
                "templates/notes.js": b"console.log('template')\n",
                "tests/check.test.js": b"console.log('test')\n",
            }
        )
    )
    assert package_scripts(mixed) == ["scripts/build.py"]
    with pytest.raises(SkillPackageError):
        inspect_skill_package(_zip({"scripts/build.py": b"print(1)\n"}))


def test_skill_install_defaults_to_china_mirrors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sandbox installs use mainland mirrors unless a valid HTTPS override is set."""
    monkeypatch.delenv("TEACHING_SANDBOX_NPM_REGISTRY", raising=False)
    monkeypatch.delenv("TEACHING_SANDBOX_PYPI_INDEX", raising=False)
    assert npm_registry() == "https://registry.npmmirror.com"
    assert pypi_index() == "https://pypi.tuna.tsinghua.edu.cn/simple"
    monkeypatch.setenv("TEACHING_SANDBOX_NPM_REGISTRY", "http://evil.example/npm")
    monkeypatch.setenv("TEACHING_SANDBOX_PYPI_INDEX", "https://pypi.example.cn/simple")
    assert npm_registry() == "https://registry.npmmirror.com"
    assert pypi_index() == "https://pypi.example.cn/simple"


def test_manifest_install_passes_china_mirrors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """npm and pip installs receive the mainland registry on the command line."""
    calls: list[tuple[list[str], dict[str, str] | None]] = []

    def fake_run(
        _workspace: Path,
        argv: list[str],
        *,
        cwd: str = "/workspace",
        network: bool,
        timeout: float,
        extra_env: dict[str, str] | None = None,
    ) -> str:
        del cwd, network, timeout
        calls.append((argv, extra_env))
        return ""

    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    monkeypatch.setattr(sandbox, "run_isolated", fake_run)
    monkeypatch.setattr(sandbox, "_node_prefix", lambda: tmp_path)
    monkeypatch.setattr(sandbox, "_python_prefix", lambda: tmp_path)
    payload = _zip(
        {
            "SKILL.md": b"# Deck",
            "package.json": b'{"name":"deck"}',
            "requirements.txt": b"six\n",
        }
    )
    sandbox.warm_skill_cache(42, str(uuid4()), payload)
    npm_argv, npm_env = calls[0]
    pip_argv, pip_env = calls[-1]
    assert "--registry" in npm_argv
    assert "https://registry.npmmirror.com" in npm_argv
    assert npm_env == {
        "NPM_CONFIG_REGISTRY": "https://registry.npmmirror.com",
        "NPM_CONFIG_DISTURL": "https://npmmirror.com/mirrors/node",
    }
    assert pip_argv[:4] == [
        "/workspace/.venv/bin/pip",
        "install",
        "-i",
        "https://pypi.tuna.tsinghua.edu.cn/simple",
    ]
    assert pip_env == {"PIP_INDEX_URL": "https://pypi.tuna.tsinghua.edu.cn/simple"}


def test_stale_sandbox_temps_are_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Abandoned session folders and skill caches older than a day are deleted."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    stale_session = sandbox.session_root(42, str(uuid4()))
    stale_skill = sandbox.skill_cache(42, str(uuid4()))
    old = time.time() - (25 * 60 * 60)
    os.utime(stale_session, (old, old))
    os.utime(stale_skill, (old, old))
    keep = str(uuid4())
    sandbox.purge_stale_temps(42, keep)
    assert not stale_session.exists()
    assert not stale_skill.exists()


def test_reused_task_has_distinct_workspaces_and_fresh_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two requests on the same task can finish independently across a skill reinstall."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path)
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    task_id = str(uuid4())
    first = UserSandbox(42, task_id)
    second = UserSandbox(42, task_id)
    first.prepare([(_SKILL, _zip({"deck/SKILL.md": b"Old", "deck/style.css": b"Old"}))])
    second.prepare([(_SKILL, _zip({"deck/SKILL.md": b"Updated"}))])
    assert first.read_file("{baseDir}/style.css", _SKILL) == "Old"
    first.close()
    assert second.read_file("{baseDir}/SKILL.md", _SKILL) == "Updated"
    assert not (second.root / "skills" / _SKILL / "deck/style.css").exists()
    second.close()


def test_python_script_uses_its_own_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The script must use the environment copied alongside that skill's files."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path)
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    run = Mock(return_value="ok")
    monkeypatch.setattr(sandbox, "run_isolated", run)
    runtime = UserSandbox(42)
    runtime.prepare([(_SKILL, _zip({"SKILL.md": b"Deck", "build.py": b"print(1)"}))])
    venv = runtime.root / "skills" / _SKILL / ".venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").touch()
    assert runtime.run_script(_SKILL, "build.py", []) == "ok"
    assert run.call_args.args[1][0] == f"/workspace/skills/{_SKILL}/.venv/bin/python"
    runtime.close()


@pytest.mark.asyncio
async def test_cancel_during_connector_discovery_cleans_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Connector setup belongs to the sandbox lifetime, even before the first model turn."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path)
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    package = _zip({"SKILL.md": b"Deck"})
    monkeypatch.setattr(interactive_pages, "_load_skill_packages", Mock(return_value=[(_SKILL, package)]))
    monkeypatch.setattr(interactive_pages, "_prepare_connectors", AsyncMock(side_effect=asyncio.CancelledError))
    request = InteractivePageHtmlRequest.model_validate({**_REQUEST, "skill_ids": [_SKILL]})
    account = interactive_pages.PageCredential(user_id=42, organization_id=7, endpoint_path="/page")
    with pytest.raises(asyncio.CancelledError):
        await interactive_pages.build_interactive_page(request, account)
    assert not list((tmp_path / "42" / "sessions").iterdir())


def test_html_request_accepts_skill_ids() -> None:
    """Older clients can omit skill IDs. New clients send at most three UUIDs."""
    assert InteractivePageHtmlRequest.model_validate(_REQUEST).skill_ids == []
    parsed = InteractivePageHtmlRequest.model_validate({**_REQUEST, "skill_ids": [_SKILL]})
    assert parsed.skill_ids == [_SKILL]
    session = InteractivePageHtmlRequest.model_validate({**_REQUEST, "session_id": _SKILL})
    assert session.session_id == _SKILL


def test_package_is_private_to_the_owner(client: TestClient, api: FastAPI, tmp_path: Path) -> None:
    """A stored archive stays on the installing account and disappears on uninstall."""
    assert client.put(f"/api/teaching-workspace/skills/{_SKILL}", json=_BUNDLE).status_code == 200
    payload = _zip({"SKILL.md": b"# Deck", "scripts/build.py": b"print('ok')\n"})
    stored = client.put(
        f"/api/teaching-workspace/skills/{_SKILL}/package",
        files={"file": ("skill.zip", payload, "application/zip")},
    )
    assert stored.status_code == 204
    archive = tmp_path / "workspace" / "42" / "skills" / f"{_SKILL}.zip"
    assert archive.read_bytes() == payload
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=7, organization_id=7)
    other = TestClient(api)
    assert (
        other.put(
            f"/api/teaching-workspace/skills/{_SKILL}/package",
            files={"file": ("skill.zip", payload, "application/zip")},
        ).status_code
        == 404
    )
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, organization_id=7)
    assert client.delete(f"/api/teaching-workspace/skills/{_SKILL}").status_code == 204
    assert not archive.exists()


def test_page_tools_stay_guidance_only_without_packages(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Selecting a skill ID without a stored package does not add sandbox tools."""
    chat = AsyncMock(
        side_effect=[
            {
                "content": "",
                "tool_calls": [
                    {"id": "call_prompt", "function": {"name": "read_prompt", "arguments": "{}"}},
                    {"id": "call_diagram", "function": {"name": "read_diagram", "arguments": "{}"}},
                    {"id": "call_skill", "function": {"name": "read_skill", "arguments": "{}"}},
                ],
            },
            {
                "content": (
                    "<!doctype html><html><head><title>水的沸点</title></head>"
                    "<body><button type='button'>揭晓</button></body></html>"
                )
            },
        ]
    )
    monkeypatch.setattr(interactive_pages, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(interactive_pages.llm_service, "chat_raw", chat)
    response = client.post("/api/teaching-workspace/page", json={**_REQUEST, "skill_ids": [_SKILL]})
    assert response.status_code == 200
    names = [tool["function"]["name"] for tool in chat.await_args_list[0].kwargs["tools"]]
    assert names == [
        "read_prompt",
        "read_diagram",
        "read_skill",
        "plan_pages",
        "write_page",
        "consult_mindmate",
    ]


def test_page_agent_reads_sandbox_inventory(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A stored package puts the skill ID and companion paths into read_skill."""
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    chat = AsyncMock(
        side_effect=[
            {
                "content": "",
                "tool_calls": [
                    {"id": "call_prompt", "function": {"name": "read_prompt", "arguments": "{}"}},
                    {"id": "call_diagram", "function": {"name": "read_diagram", "arguments": "{}"}},
                    {"id": "call_skill", "function": {"name": "read_skill", "arguments": "{}"}},
                ],
            },
            {
                "content": (
                    "<!doctype html><html><head><title>水的沸点</title></head>"
                    "<body><button type='button'>揭晓</button></body></html>"
                )
            },
        ]
    )
    monkeypatch.setattr(interactive_pages, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(interactive_pages.llm_service, "chat_raw", chat)
    assert client.put(f"/api/teaching-workspace/skills/{_SKILL}", json=_BUNDLE).status_code == 200
    payload = _zip({"SKILL.md": b"# Deck", "references/scene.md": b"Pick a classroom scene.\n"})
    stored = client.put(
        f"/api/teaching-workspace/skills/{_SKILL}/package",
        files={"file": ("skill.zip", payload, "application/zip")},
    )
    assert stored.status_code == 204
    response = client.post(
        "/api/teaching-workspace/page",
        json={**_REQUEST, "skill": "Use cards.", "skill_ids": [_SKILL]},
    )
    assert response.status_code == 200
    names = [tool["function"]["name"] for tool in chat.await_args_list[0].kwargs["tools"]]
    assert "list_skill_files" in names
    assert "read_skill_file" in names
    tool_text = "\n".join(
        message["content"] for message in chat.await_args_list[1].kwargs["messages"] if message["role"] == "tool"
    )
    assert "Use cards." in tool_text
    assert f"skill_id: {_SKILL}" in tool_text
    assert "references/scene.md" in tool_text


def test_denied_user_namespace_disables_scripts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An installed unshare binary does not guarantee permission to map the user."""
    monkeypatch.setattr(sandbox, "_docker_ready", lambda: False)
    monkeypatch.setattr("shutil.which", Mock(return_value="/usr/bin/unshare"))
    probe = Mock(return_value=SimpleNamespace(returncode=1))
    monkeypatch.setattr("subprocess.run", probe)
    assert not sandbox_available()
    with pytest.raises(SandboxError, match="Sandbox unavailable"):
        run_isolated(tmp_path / "work", ["python", "lesson.py"], network=False, timeout=5)
    assert not (tmp_path / "work").exists()
    for call in probe.call_args_list:
        assert "--map-root-user" in call.args[0]
        assert call.args[0][-2:] == ["--net", "true"]
    assert probe.called


@pytest.mark.skipif(not sandbox_available(), reason="Host cannot start an isolated sandbox")
def test_sandbox_hides_host_files_and_other_accounts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A skill command cannot read the project secret, the host home, or another account."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    secret = tmp_path / "host-secret.txt"
    secret.write_text("do-not-leak", encoding="utf-8")
    other = sandbox.skill_cache(7, str(uuid4()))
    (other / "private.txt").write_text("other-account", encoding="utf-8")
    workspace = sandbox.user_root(42) / "runs" / "probe"
    workspace.mkdir(parents=True)
    (workspace / "hello.py").write_text("print('ran')\n", encoding="utf-8")
    script = (
        "import os\n"
        f"print(os.path.exists({str(secret)!r}))\n"
        "print(os.path.exists('/home/royw/src/MindGraph/.env'))\n"
        f"print(os.path.exists({str(other / 'private.txt')!r}))\n"
        "print(open('/workspace/hello.py', encoding='utf-8').read())\n"
    )
    (workspace / "probe.py").write_text(script, encoding="utf-8")
    output = run_isolated(workspace, ["/opt/python/bin/python", "/workspace/probe.py"], network=False, timeout=20)
    lines = output.splitlines()
    assert lines[0] == "False"
    assert lines[1] == "False"
    assert lines[2] == "False"
    assert "print('ran')" in output


@pytest.mark.skipif(not sandbox_available(), reason="Host cannot start an isolated sandbox")
def test_user_sandbox_runs_only_indexed_scripts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prepared packages can run their own script and cannot escape the allowlist."""
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    skill_id = str(uuid4())
    runtime = UserSandbox(42)
    try:
        runtime.prepare(
            [
                (
                    skill_id,
                    _zip(
                        {
                            "SKILL.md": b"# Deck",
                            "data.txt": b"cwd-ok\n",
                            "scripts/hello.py": b"print(open('data.txt', encoding='utf-8').read())\n",
                            "templates/notes.js": b"console.log('template')\n",
                        }
                    ),
                )
            ]
        )
        assert runtime.prepared
        assert "cwd-ok" in runtime.run_script(skill_id, "scripts/hello.py", [])
        with pytest.raises(SandboxError):
            runtime.run_script(skill_id, "templates/notes.js", [])
        with pytest.raises(SandboxError):
            runtime.run_script(skill_id, "../hello.py", [])
        with pytest.raises(SandboxError):
            runtime.read_file("../outside.txt")
    finally:
        runtime.close()


def test_session_sandbox_reads_companion_files_and_stays_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Markdown and CSS skills stay readable. Another session cannot see them."""
    monkeypatch.setattr(sandbox, "sandbox_available", lambda: True)
    monkeypatch.setattr(sandbox, "SANDBOX_ROOT", tmp_path / "sandbox")
    skill_id = str(uuid4())
    first_id = str(uuid4())
    second_id = str(uuid4())
    long_text = "课堂模板" * 5000
    payload = _zip(
        {
            "SKILL.md": b"---\nname: deck\ndescription: Use the starter CSS.\n---\nRead viewport-base.css.\n",
            "viewport-base.css": b"body { color: #111; }\n",
            "references/scenario-routing.md": b"Pick a classroom scene.\n",
            "templates/page.html": long_text.encode(),
        }
    )
    first = UserSandbox(42, first_id)
    second = UserSandbox(42, second_id)
    first.prepare([(skill_id, payload)])
    second.prepare([(skill_id, payload)])
    assert first.prepared
    assert "viewport-base.css" in first.list_files(skill_id)
    assert "color: #111" in first.read_file("{baseDir}/viewport-base.css", skill_id)
    assert "classroom scene" in first.read_file(f"skills/{skill_id}/references/scenario-routing.md")
    assert first.read_file("templates/page.html", skill_id) == long_text
    assert skill_id in first.inventory()
    with pytest.raises(SandboxError):
        second.read_file(str(first.root / "skills" / skill_id / "viewport-base.css"))
    assert first.root != second.root
    assert first.root.is_dir()
    first.close()
    assert not first.root.exists()
    assert second.root.is_dir()
    second.close()
    assert not second.root.exists()
