"""Wrap the local teacher handout HTML around one diagram spec.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

TEACHER_BOOT_SCRIPT_ID = "mindgraph-teacher-boot"
TEACHER_BOOT_DIAGRAM_ID = "teacher-boot"
_HEAD_CLOSE = "</head>"
_BOOT_SCRIPT_RE = re.compile(
    rf'<script\b[^>]*\bid=["\']{TEACHER_BOOT_SCRIPT_ID}["\'][^>]*>.*?</script>',
    re.IGNORECASE | re.DOTALL,
)


def teacher_handout_html_path(*, canvas_only: bool = False) -> Path:
    """Teacher HTML in the skill folder, then the frontend build output."""
    override = (os.environ.get("TEACHER_HANDOUT_HTML") or "").strip()
    if override:
        return Path(override)
    repo = Path(__file__).resolve().parents[2]
    skill = repo / "openclaw" / "skills" / "mindgraph"
    candidates: list[Path] = []
    if canvas_only:
        candidates.extend(
            [
                skill / "examples" / "mindgraph-canvas.html",
                repo / "frontend" / "dist-teacher-canvas" / "mindgraph-canvas.html",
            ]
        )
    candidates.extend(
        [
            skill / "mindgraph-teacher.html",
            repo / "frontend" / "dist-teacher" / "mindgraph-teacher.html",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def load_teacher_handout_html(*, canvas_only: bool = False) -> str | None:
    """Return the teacher handout HTML, or None when the file is missing."""
    path = teacher_handout_html_path(canvas_only=canvas_only)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def build_teacher_boot_payload(
    *,
    title: str,
    diagram_type: str,
    spec: dict[str, Any],
    language: str = "zh",
    canvas_only: bool = True,
    storage_id: str = "",
) -> dict[str, Any]:
    """Boot JSON the teacher runtime reads from the HTML file."""
    return {
        "canvasOnly": canvas_only,
        "storageId": (storage_id or uuid.uuid4().hex),
        "diagramId": TEACHER_BOOT_DIAGRAM_ID,
        "title": title,
        "diagram_type": diagram_type,
        "spec": spec,
        "language": language or "zh",
    }


def inject_teacher_boot(html: str, boot: dict[str, Any]) -> str:
    """Insert or replace the boot JSON tag in the teacher handout."""
    payload = json.dumps(boot, ensure_ascii=False).replace("<", "\\u003c")
    tag = f'<script type="application/json" id="{TEACHER_BOOT_SCRIPT_ID}">{payload}</script>'
    if _BOOT_SCRIPT_RE.search(html):
        return _BOOT_SCRIPT_RE.sub(tag, html, count=1)
    lowered = html.lower()
    close_at = lowered.find(_HEAD_CLOSE)
    if close_at >= 0:
        return html[:close_at] + tag + html[close_at:]
    return tag + html


def wrap_teacher_diagram_html(
    *,
    title: str,
    diagram_type: str,
    spec: dict[str, Any],
    language: str = "zh",
    canvas_only: bool = True,
    template_html: str = "",
) -> tuple[str | None, str]:
    """Return canvas HTML for one diagram, or an error code."""
    html = template_html or load_teacher_handout_html(canvas_only=canvas_only)
    if not html:
        return None, "teacher_html_missing"
    cleaned_title = title.strip()
    cleaned_type = diagram_type.strip()
    if not cleaned_title or not cleaned_type or not spec:
        return None, "invalid_diagram"
    boot = build_teacher_boot_payload(
        title=cleaned_title,
        diagram_type=cleaned_type,
        spec=spec,
        language=language,
        canvas_only=canvas_only,
    )
    return inject_teacher_boot(html, boot), ""
