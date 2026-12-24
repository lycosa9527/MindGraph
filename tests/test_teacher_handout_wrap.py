"""Wrap the teacher handout HTML around one diagram spec."""

from __future__ import annotations

from pathlib import Path

import pytest

from services.workbuddy.teacher_handout import (
    TEACHER_BOOT_SCRIPT_ID,
    inject_teacher_boot,
    wrap_teacher_diagram_html,
)

_TEMPLATE = "<!doctype html><html><head><title>MindGraph 教师版</title></head><body><div id='app'></div></body></html>"


def test_wrap_teacher_diagram_injects_canvas_only_boot() -> None:
    """Canvas-only pages carry the spec and strip-gallery flag."""
    html, error = wrap_teacher_diagram_html(
        title="光合作用",
        diagram_type="mind_map",
        spec={"topic": "光合作用", "children": []},
        template_html=_TEMPLATE,
    )
    assert error == ""
    assert html is not None
    assert TEACHER_BOOT_SCRIPT_ID in html
    assert '"canvasOnly": true' in html
    assert "光合作用" in html
    assert "mind_map" in html
    assert html.index(TEACHER_BOOT_SCRIPT_ID) < html.lower().index("</head>")


def test_inject_teacher_boot_replaces_an_existing_tag() -> None:
    """A second wrap updates the boot payload instead of stacking tags."""
    first = inject_teacher_boot(_TEMPLATE, {"title": "旧", "canvasOnly": True})
    second = inject_teacher_boot(first, {"title": "新", "canvasOnly": False})
    assert second.count(TEACHER_BOOT_SCRIPT_ID) == 1
    assert "新" in second
    assert "旧" not in second


def test_wrap_teacher_diagram_requires_built_handout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Missing teacher HTML is a clear error, even when a local build exists."""
    monkeypatch.setenv("TEACHER_HANDOUT_HTML", str(tmp_path / "missing.html"))
    html, error = wrap_teacher_diagram_html(
        title="光合作用",
        diagram_type="mind_map",
        spec={"topic": "光合作用"},
    )
    assert html is None
    assert error == "teacher_html_missing"
