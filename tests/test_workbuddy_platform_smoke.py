"""Smoke coverage for WorkBuddy MCP tools, share tokens, and canvas commands."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from services.auth.embed_session_handoff import sanitize_embed_next_path
from services.workbuddy.library import sanitize_share_token
from services.workbuddy.locks import command_blocked_during_practice

_REPO = Path(__file__).resolve().parents[1]
_TOOL_FILES = (
    _REPO / "services" / "mcp" / "workbuddy_tools.py",
    _REPO / "services" / "mcp" / "workbuddy_library_tools.py",
    _REPO / "services" / "mcp" / "workbuddy_course_tools.py",
)
_COMMAND_FILES = (
    _REPO / "frontend" / "src" / "composables" / "workbuddy" / "workbuddyCanvasCommands.ts",
    _REPO / "frontend" / "src" / "composables" / "workbuddy" / "workbuddyCanvasChrome.ts",
    _REPO / "frontend" / "src" / "composables" / "workbuddy" / "workbuddyCanvasTeaching.ts",
)

_REQUIRED_TOOLS = frozenset(
    {
        "list_diagrams",
        "search_diagrams",
        "open_diagram",
        "create_diagram",
        "open_library",
        "read_diagram",
        "save_diagram",
        "rename_diagram",
        "duplicate_diagram",
        "pin_diagram",
        "delete_diagram",
        "add_node",
        "update_node",
        "delete_node",
        "move_node",
        "canvas_command",
        "start_drag_practice",
        "drop_drag_practice_chip",
        "start_learning_sheet",
        "list_folders",
        "create_folder",
        "rename_folder",
        "delete_folder",
        "move_diagram_to_folder",
        "save_diagram_to_folder",
        "export_diagram",
        "list_learning_sheets",
        "open_gallery",
        "list_snapshots",
        "export_diagram_png",
        "open_learning_sheet",
        "open_share",
        "save_course_resource",
        "save_interactive_diagram",
        "list_course_resources",
        "open_course_resource",
        "share_course_resource",
    }
)

_REQUIRED_COMMANDS = frozenset(
    {
        "add_node",
        "insert_action",
        "update_node",
        "delete_node",
        "move_node",
        "collapse_node",
        "expand_node",
        "save",
        "export",
        "export_worksheet_pdf",
        "export_worksheet_docx",
        "insert_summary",
        "delete_summary",
        "clear_adornments",
        "set_flow_structure",
        "import_spec",
        "import_mg",
        "share_link",
        "classroom_start",
        "start_drag_practice",
        "start_learning_sheet",
        "read_live",
        "auto_complete",
        "explain_node",
        "translate",
        "one_sentence",
    }
)


def _mcp_tool_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for child in node.body:
            if not isinstance(child, ast.AsyncFunctionDef):
                continue
            for decorator in child.decorator_list:
                if (
                    isinstance(decorator, ast.Call)
                    and isinstance(decorator.func, ast.Attribute)
                    and decorator.func.attr == "tool"
                ):
                    names.add(child.name)
    return names


def _dispatcher_commands() -> set[str]:
    names: set[str] = set()
    single = re.compile(r"""(?:name|command) === ['"]([a-z0-9_]+)['"]""")
    paired = re.compile(
        r"""(?:name|command) === ['"]([a-z0-9_]+)['"] \|\| """
        r"""(?:name|command) === ['"]([a-z0-9_]+)['"]"""
    )
    for path in _COMMAND_FILES:
        text = path.read_text(encoding="utf-8")
        names.update(single.findall(text))
        for left, right in paired.findall(text):
            names.add(left)
            names.add(right)
    return names


def test_workbuddy_mcp_tools_cover_canvas_and_library() -> None:
    """Registered WorkBuddy tools include library, canvas, teaching, and share."""
    found: set[str] = set()
    for path in _TOOL_FILES:
        found.update(_mcp_tool_names(path))
    missing = sorted(_REQUIRED_TOOLS - found)
    assert missing == []


def test_workbuddy_dispatcher_covers_native_platform_commands() -> None:
    """The owner-tab dispatcher handles the native ribbon and teaching commands."""
    found = _dispatcher_commands()
    missing = sorted(_REQUIRED_COMMANDS - found)
    assert missing == []


def test_share_token_and_embed_path_accept_library_share_links() -> None:
    """Share tokens survive URL paste, and embed handoff keeps /l/:token."""
    assert sanitize_share_token("abc_DEF-12") == "abc_DEF-12"
    assert sanitize_share_token("https://example.test/l/tok_9?x=1") == "tok_9"
    assert sanitize_share_token("../etc") is None
    assert sanitize_embed_next_path("/l/tok_9") == "/l/tok_9"
    assert sanitize_embed_next_path("/my-library") == "/my-library"
    assert sanitize_embed_next_path("/c/abcdEFGH12345678") == "/c/abcdEFGH12345678"


def test_new_node_edits_stay_blocked_during_drag_practice() -> None:
    """Summary delete, adornment clear, and .mg import wait until practice exits."""
    assert command_blocked_during_practice("delete_summary") is True
    assert command_blocked_during_practice("clear_adornments") is True
    assert command_blocked_during_practice("import_mg") is True
    assert command_blocked_during_practice("set_appearance") is True
    assert command_blocked_during_practice("reset_template") is True
    assert command_blocked_during_practice("read_live") is False
