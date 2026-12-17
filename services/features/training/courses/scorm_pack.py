"""SCORM 1.2 zip for one course: manifest, player, course.json, and the course files."""

from __future__ import annotations

import io
import json
import zipfile
from html import escape
from typing import Any

from services.features.training.courses.scorm_player import PLAYER_HTML
from services.features.training.roles.catalog import is_training_role_id, packed_role_filename
from services.features.training.storage.keys import MIME_SUFFIX

_STEP_ASSET_FIELDS = (
    "asset_id",
    "thumb_id",
    "voice_asset_id",
    "glasses_voice_asset_id",
    "music_asset_id",
)
_DROPPED_URLS = (
    "asset_url",
    "thumb_url",
    "voice_url",
    "glasses_voice_url",
    "music_url",
)


def _suffix(mime: str, logical_key: str) -> str:
    known = MIME_SUFFIX.get(mime)
    if known:
        return known
    dot = logical_key.rfind(".")
    if dot >= 0 and 1 < len(logical_key) - dot <= 8:
        return logical_key[dot:].lower()
    return ".bin"


def _xml(value: object) -> str:
    return escape(str(value or ""), quote=True)


def archive_step(step: dict[str, Any]) -> dict[str, Any]:
    """Drop server URLs. Asset ids stay so MindGraph can import the course again."""
    row = dict(step)
    for field in _DROPPED_URLS:
        row.pop(field, None)
    background = row.get("background")
    if isinstance(background, dict):
        painted = dict(background)
        painted.pop("image_url", None)
        row["background"] = painted
    overlays = row.get("overlays")
    if isinstance(overlays, list):
        cleaned: list[Any] = []
        for item in overlays:
            if not isinstance(item, dict):
                cleaned.append(item)
                continue
            copy = dict(item)
            copy.pop("src", None)
            cleaned.append(copy)
        row["overlays"] = cleaned
    return row


def _add_id(found: set[str], value: object) -> None:
    if isinstance(value, str) and value.strip():
        found.add(value.strip())


def referenced_asset_ids(steps: list[dict[str, Any]], cover_id: str | None) -> set[str]:
    """Asset ids the slides and the cover actually point at."""
    found: set[str] = set()
    _add_id(found, cover_id)
    for step in steps:
        for field in _STEP_ASSET_FIELDS:
            _add_id(found, step.get(field))
        background = step.get("background")
        if isinstance(background, dict):
            _add_id(found, background.get("asset_id"))
        overlays = step.get("overlays")
        if not isinstance(overlays, list):
            continue
        for item in overlays:
            if isinstance(item, dict):
                _add_id(found, item.get("asset_id"))
    return found


def referenced_roles(steps: list[dict[str, Any]]) -> set[str]:
    """Built-in mascot ids drawn on the slides."""
    found: set[str] = set()
    for step in steps:
        overlays = step.get("overlays")
        if not isinstance(overlays, list):
            continue
        for item in overlays:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or item.get("glyph") or "").strip()
            if is_training_role_id(role):
                found.add(role)
    return found


def referenced_vod_ids(steps: list[dict[str, Any]]) -> set[str]:
    """Library videos. The bytes stay in the VOD service."""
    found: set[str] = set()
    for step in steps:
        _add_id(found, step.get("vod_media_id"))
    return found


def playable_indexes(steps: list[dict[str, Any]]) -> list[int]:
    """Slides the LMS player shows. Hidden slides stay in course.json."""
    return [index for index, step in enumerate(steps) if not step.get("hidden")]


def _manifest(course_id: str, title: str, files: list[str]) -> str:
    file_rows = "\n".join(f'      <file href="{_xml(href)}"/>' for href in files)
    identifier = f"MG-{course_id}"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier="{_xml(identifier)}" version="1.0"
  xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2"
  xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd">
  <metadata>
    <schema>ADL SCORM</schema>
    <schemaversion>1.2</schemaversion>
  </metadata>
  <organizations default="MG-ORG">
    <organization identifier="MG-ORG">
      <title>{_xml(title)}</title>
      <item identifier="ITEM-COURSE" identifierref="RES-COURSE">
        <title>{_xml(title)}</title>
      </item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="RES-COURSE" type="webcontent" adlcp:scormtype="sco" href="index.html">
{file_rows}
    </resource>
  </resources>
</manifest>
"""


def assemble_scorm_zip(
    course: dict[str, Any],
    *,
    cover_id: str | None,
    asset_bytes: dict[str, tuple[bytes, str, str]],
    role_bytes: dict[str, bytes],
) -> bytes:
    """Build the zip. asset_bytes maps id to (bytes, mime, logical key)."""
    steps = [step for step in course.get("steps") or [] if isinstance(step, dict)]
    archived = [archive_step(step) for step in steps]
    files: dict[str, dict[str, str]] = {}
    blobs: list[tuple[str, bytes]] = [("index.html", PLAYER_HTML.encode("utf-8"))]
    missing: list[dict[str, str]] = []
    for asset_id in sorted(referenced_asset_ids(steps, cover_id)):
        packed = asset_bytes.get(asset_id)
        if packed is None:
            missing.append({"kind": "asset", "id": asset_id})
            continue
        data, mime, logical_key = packed
        path = f"assets/{asset_id}{_suffix(mime, logical_key)}"
        files[asset_id] = {"path": path, "mime": mime}
        blobs.append((path, data))
    roles: dict[str, str] = {}
    for role_id in sorted(referenced_roles(steps)):
        data = role_bytes.get(role_id)
        if data is None:
            missing.append({"kind": "role", "id": role_id})
            continue
        path = f"roles/{packed_role_filename(role_id)}"
        roles[role_id] = path
        blobs.append((path, data))
    for vod_id in sorted(referenced_vod_ids(steps)):
        missing.append({"kind": "vod", "id": vod_id})
    raw_title = course.get("title_i18n")
    raw_description = course.get("description_i18n")
    title_i18n = raw_title if isinstance(raw_title, dict) else {}
    description_i18n = raw_description if isinstance(raw_description, dict) else {}
    title = str(title_i18n.get("zh") or title_i18n.get("en") or course.get("title") or "Course")
    document = {
        "format": "mindgraph-course",
        "scorm": "1.2",
        "id": course.get("id"),
        "title_i18n": title_i18n,
        "description_i18n": description_i18n,
        "status": course.get("status") or "draft",
        "cover_asset_id": cover_id,
        "steps": archived,
        "pack": {
            "files": files,
            "roles": roles,
            "play": playable_indexes(steps),
            "missing": missing,
        },
    }
    encoded = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    blobs.append(("course.json", encoded))
    listed = [name for name, _ in blobs]
    manifest = _manifest(str(course.get("id") or "course"), title, listed)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("imsmanifest.xml", manifest)
        for name, data in blobs:
            archive.writestr(name, data)
    return buffer.getvalue()
