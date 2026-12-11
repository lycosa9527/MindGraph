"""Request DB sessions close when the handler returns, not after the body is sent."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SCANNED_DIRS = ("routers", "services", "utils", "config", "agents", "clients")
_SESSION_DEPENDENCIES = {"get_async_db", "get_learning_space_db"}


def _unscoped_session_depends(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "Depends" or not node.args:
            continue
        target = node.args[0]
        if not isinstance(target, ast.Name) or target.id not in _SESSION_DEPENDENCIES:
            continue
        scope = next((kw.value for kw in node.keywords if kw.arg == "scope"), None)
        if not (isinstance(scope, ast.Constant) and scope.value == "function"):
            found.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


def test_session_dependencies_are_function_scoped() -> None:
    """A request-scoped session holds its pooled connection through SSE and slow downloads."""
    offenders: list[str] = []
    for folder in _SCANNED_DIRS:
        for path in sorted((ROOT / folder).rglob("*.py")):
            offenders.extend(_unscoped_session_depends(path))
    assert not offenders, "Use Depends(..., scope='function'): " + ", ".join(offenders)
