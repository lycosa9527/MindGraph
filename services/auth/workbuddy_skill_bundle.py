"""Build the WorkBuddy / OpenClaw skill zip with filled account.json and .env."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

ACCOUNT_JSON_NAME = "account.json"
DOTENV_NAME = ".env"
MCP_JSON_NAME = "mcp.json"
_SKIP_ACCOUNT_NAMES = frozenset({ACCOUNT_JSON_NAME, "demo.json", DOTENV_NAME, MCP_JSON_NAME})


def _origin(base_url: str) -> str:
    """Strip trailing slash from the public origin."""
    return base_url.rstrip("/")


def build_account_json_text(base_url: str, account: str, token: str) -> str:
    """Skill-folder credentials. Flat keys plus skills.entries.env."""
    origin = _origin(base_url)
    env = {
        "MINDGRAPH_BASE_URL": origin,
        "MINDGRAPH_ACCOUNT": account,
        "MINDGRAPH_TOKEN": token,
    }
    payload = {
        **env,
        "skills": {
            "entries": {
                "mindgraph": {
                    "enabled": True,
                    "env": env,
                }
            }
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def build_mcp_json_text(base_url: str, account: str, token: str) -> str:
    """Filled WorkBuddy custom-connector snippet."""
    origin = _origin(base_url)
    payload = {
        "mcpServers": {
            "mindgraph": {
                "type": "streamableHttp",
                "url": f"{origin}/api/mcp",
                "timeout": 180000,
                "headers": {
                    "Authorization": f"Bearer {token}",
                    "X-MG-Account": account,
                    "X-MG-Client": "workbuddy",
                },
            }
        }
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def build_skill_dotenv_text(base_url: str, account: str, token: str) -> str:
    """Per-skill .env for hosts that load env from the skill folder."""
    origin = _origin(base_url)
    return f"MINDGRAPH_BASE_URL={origin}\nMINDGRAPH_ACCOUNT={account}\nMINDGRAPH_TOKEN={token}\n"


def _should_skip_path(relative: Path) -> bool:
    """True when the path must not enter the skill zip."""
    parts = relative.parts
    if "__pycache__" in parts:
        return True
    if relative.name in _SKIP_ACCOUNT_NAMES:
        return True
    return any(part.startswith(".") for part in parts)


def zip_skill_directory(
    source_dir: Path,
    arc_root_name: str,
    base_url: str,
    account: str,
    token: str,
) -> bytes:
    """Zip the skill tree and add generated account.json plus .env."""
    if not source_dir.is_dir():
        raise FileNotFoundError(str(source_dir))
    account_json_text = build_account_json_text(base_url, account, token)
    dotenv_text = build_skill_dotenv_text(base_url, account, token)
    mcp_json_text = build_mcp_json_text(base_url, account, token)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in source_dir.rglob("*"):
            if not path.is_file():
                continue
            try:
                rel = path.relative_to(source_dir)
            except ValueError:
                continue
            if _should_skip_path(rel):
                continue
            zf.write(path, arcname=f"{arc_root_name}/{rel.as_posix()}")
        zf.writestr(
            f"{arc_root_name}/{ACCOUNT_JSON_NAME}",
            account_json_text.encode("utf-8"),
        )
        zf.writestr(
            f"{arc_root_name}/{DOTENV_NAME}",
            dotenv_text.encode("utf-8"),
        )
        zf.writestr(
            f"{arc_root_name}/{MCP_JSON_NAME}",
            mcp_json_text.encode("utf-8"),
        )
        canvas_arc = f"{arc_root_name}/examples/mindgraph-canvas.html"
        canvas_html = _canvas_example_html(source_dir)
        if canvas_html is not None and canvas_arc not in zf.namelist():
            zf.writestr(canvas_arc, canvas_html)
        teacher_arc = f"{arc_root_name}/mindgraph-teacher.html"
        teacher_html = _teacher_handout_html(source_dir)
        if teacher_html is not None and teacher_arc not in zf.namelist():
            zf.writestr(teacher_arc, teacher_html)
    return buffer.getvalue()


_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILL_DIR = _REPO_ROOT / "openclaw" / "skills" / "mindgraph"


def _canvas_example_html(source_dir: Path) -> bytes | None:
    """Canvas-only teacher HTML for WorkBuddy to copy and edit."""
    bundled = source_dir / "examples" / "mindgraph-canvas.html"
    if bundled.is_file():
        return bundled.read_bytes()
    if source_dir.resolve() != _SKILL_DIR:
        return None
    built = _REPO_ROOT / "frontend" / "dist-teacher-canvas" / "mindgraph-canvas.html"
    if built.is_file():
        return built.read_bytes()
    return None


def _teacher_handout_html(source_dir: Path) -> bytes | None:
    """Full teacher handout HTML, packed when the server has built it."""
    bundled = source_dir / "mindgraph-teacher.html"
    if bundled.is_file():
        return bundled.read_bytes()
    if source_dir.resolve() != _SKILL_DIR:
        return None
    built = _REPO_ROOT / "frontend" / "dist-teacher" / "mindgraph-teacher.html"
    if built.is_file():
        return built.read_bytes()
    return None
