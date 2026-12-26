"""WorkBuddy skill zip embeds filled account.json and .env."""

from __future__ import annotations

import json
import zipfile
from io import BytesIO
from pathlib import Path

from services.auth.workbuddy_skill_bundle import (
    ACCOUNT_JSON_NAME,
    CANVAS_HTML_NAME,
    DOTENV_NAME,
    MCP_JSON_NAME,
    TEACHER_HTML_NAME,
    build_account_json_text,
    build_mcp_json_text,
    build_skill_dotenv_text,
    zip_skill_directory,
)

_SKILL_DIR = Path(__file__).resolve().parents[1] / "openclaw" / "skills" / "mindgraph"
_REPO_ACCOUNT = _SKILL_DIR / "account.json"


def test_repo_account_json_is_placeholder() -> None:
    """Git copy must not ship a real mgat_ secret."""
    payload = json.loads(_REPO_ACCOUNT.read_text(encoding="utf-8"))
    token = payload["MINDGRAPH_TOKEN"]
    assert token.startswith("mgat_")
    assert "paste_token" in token


def test_build_account_json_has_flat_and_env_keys() -> None:
    """Agent can read top-level keys or skills.entries.env."""
    text = build_account_json_text(
        "https://test.mindspringedu.com/",
        "13800000000",
        "mgat_unit_test_token",
    )
    payload = json.loads(text)
    assert payload["MINDGRAPH_BASE_URL"] == "https://test.mindspringedu.com"
    assert payload["MINDGRAPH_ACCOUNT"] == "13800000000"
    assert payload["MINDGRAPH_TOKEN"] == "mgat_unit_test_token"
    env = payload["skills"]["entries"]["mindgraph"]["env"]
    assert env["MINDGRAPH_TOKEN"] == "mgat_unit_test_token"


def test_build_skill_dotenv_has_three_keys() -> None:
    """Skill-folder .env uses the same three keys."""
    text = build_skill_dotenv_text("https://example.test/", "13800000000", "mgat_filled")
    assert "MINDGRAPH_BASE_URL=https://example.test\n" in text
    assert "MINDGRAPH_ACCOUNT=13800000000\n" in text
    assert "MINDGRAPH_TOKEN=mgat_filled\n" in text


def test_zip_skill_writes_account_json_and_dotenv(tmp_path: Path) -> None:
    """Zip keeps SKILL.md and writes generated account.json plus .env."""
    (tmp_path / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    (tmp_path / ACCOUNT_JSON_NAME).write_text('{"MINDGRAPH_TOKEN":"mgat_placeholder"}\n')
    (tmp_path / "demo.json").write_text("{}\n", encoding="utf-8")
    raw = zip_skill_directory(
        tmp_path,
        "mindgraph",
        "https://example.test",
        "13800000000",
        "mgat_filled",
    )
    with zipfile.ZipFile(BytesIO(raw)) as zf:
        names = set(zf.namelist())
        assert "mindgraph/SKILL.md" in names
        assert f"mindgraph/{ACCOUNT_JSON_NAME}" in names
        assert f"mindgraph/{DOTENV_NAME}" in names
        assert f"mindgraph/{MCP_JSON_NAME}" in names
        mcp = json.loads(zf.read("mindgraph/mcp.json"))
        assert "mindgraph/demo.json" not in names
        payload = json.loads(zf.read("mindgraph/account.json"))
        dotenv = zf.read("mindgraph/.env").decode("utf-8")
    assert payload["MINDGRAPH_TOKEN"] == "mgat_filled"
    assert payload["MINDGRAPH_ACCOUNT"] == "13800000000"
    assert "MINDGRAPH_TOKEN=mgat_filled" in dotenv
    server = mcp["mcpServers"]["mindgraph"]
    assert server["url"] == "https://example.test/api/mcp"
    assert server["headers"]["Authorization"] == "Bearer mgat_filled"
    assert server["timeout"] == 180000


def test_build_mcp_json_uses_workbuddy_client() -> None:
    """Connector snippet authenticates as WorkBuddy."""
    payload = json.loads(build_mcp_json_text("https://example.test/", "13800000000", "mgat_filled"))
    headers = payload["mcpServers"]["mindgraph"]["headers"]
    assert headers["X-MG-Client"] == "workbuddy"
    assert headers["X-MG-Account"] == "13800000000"


def test_zip_skill_includes_canvas_html_example(tmp_path: Path) -> None:
    """Download zip ships the canvas-only teacher handout from the skill folder."""
    (tmp_path / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    examples = tmp_path / "examples"
    examples.mkdir()
    (examples / CANVAS_HTML_NAME).write_text(
        '<script type="application/json" id="mindgraph-teacher-boot">{}</script>\n',
        encoding="utf-8",
    )
    raw = zip_skill_directory(
        tmp_path,
        "mindgraph",
        "https://example.test",
        "13800000000",
        "mgat_filled",
    )
    with zipfile.ZipFile(BytesIO(raw)) as zf:
        html = zf.read(f"mindgraph/examples/{CANVAS_HTML_NAME}").decode("utf-8")
    assert "mindgraph-teacher-boot" in html


def test_zip_skill_includes_teacher_html_when_present(tmp_path: Path) -> None:
    """Download zip ships the full teacher handout from the skill folder."""
    (tmp_path / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    (tmp_path / TEACHER_HTML_NAME).write_text(
        "<html><body>teacher-handout</body></html>\n",
        encoding="utf-8",
    )
    raw = zip_skill_directory(
        tmp_path,
        "mindgraph",
        "https://example.test",
        "13800000000",
        "mgat_filled",
    )
    with zipfile.ZipFile(BytesIO(raw)) as zf:
        html = zf.read(f"mindgraph/{TEACHER_HTML_NAME}").decode("utf-8")
    assert "teacher-handout" in html


def test_tmp_skill_zip_does_not_pull_repo_teacher_html(tmp_path: Path) -> None:
    """A skill folder without HTML stays without HTML."""
    (tmp_path / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    raw = zip_skill_directory(
        tmp_path,
        "mindgraph",
        "https://example.test",
        "13800000000",
        "mgat_filled",
    )
    with zipfile.ZipFile(BytesIO(raw)) as zf:
        names = set(zf.namelist())
    assert f"mindgraph/examples/{CANVAS_HTML_NAME}" not in names
    assert f"mindgraph/{TEACHER_HTML_NAME}" not in names


def test_repo_skill_zip_packs_html_from_the_skill_folder() -> None:
    """Account download copies built HTML into the skill folder, then zips it."""
    raw = zip_skill_directory(
        _SKILL_DIR,
        "mindgraph",
        "https://example.test",
        "13800000000",
        "mgat_filled",
    )
    repo = Path(__file__).resolve().parents[1]
    canvas_ready = (_SKILL_DIR / "examples" / CANVAS_HTML_NAME).is_file() or (
        repo / "frontend" / "dist-teacher-canvas" / CANVAS_HTML_NAME
    ).is_file()
    teacher_ready = (_SKILL_DIR / TEACHER_HTML_NAME).is_file() or (
        repo / "frontend" / "dist-teacher" / TEACHER_HTML_NAME
    ).is_file()
    with zipfile.ZipFile(BytesIO(raw)) as zf:
        names = set(zf.namelist())
    if canvas_ready:
        assert (_SKILL_DIR / "examples" / CANVAS_HTML_NAME).is_file()
        assert f"mindgraph/examples/{CANVAS_HTML_NAME}" in names
    if teacher_ready:
        assert (_SKILL_DIR / TEACHER_HTML_NAME).is_file()
        assert f"mindgraph/{TEACHER_HTML_NAME}" in names
